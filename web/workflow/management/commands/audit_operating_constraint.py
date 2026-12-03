"""Measure incomplete room evidence on a disposable copy of the frozen Fall replay."""

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow import demo_tree, pr70, services
from workflow.application_evidence import audit_timetables, summarize
from workflow.management.commands.audit_pipeline_evidence import department_state
from workflow.physical_capacity import ledger
from workflow.setup_models import SemesterRoom


def experiment(term, department, prepared, room_count):
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    before = department_state(term, demo_tree._roster(term))
    original_rooms = dict(term.setup_rooms.values_list("room", "status"))

    def run():
        roster = demo_tree._roster(term)
        if set(roster) != set(prepared["requests"]) or set(roster) - set(department):
            raise CommandError("Prepared inputs and department cohort do not match.")
        result = pr70.build(term, roster, artifact, prepared,
                            existing_reviews={}, existing_recommendations={})
        facts = ledger(term, replay=True)
        summary, rows = summarize(term, roster, result, department, facts)
        return roster, result, facts, {
            "summary": summary,
            "timetable_checks": audit_timetables(term, roster, result),
            "review_reasons": dict(Counter(
                result["allocations"][str(row.pk)].get("review", "")
                for row, outcome in zip(roster.values(), rows, strict=True)
                if not outcome["offered"]
            )),
        }

    roster, baseline_result, baseline_facts, baseline = run()
    offered = {item["section_id"] for item in baseline_result["allocations"].values()
               if item.get("section_id")}
    candidates = sorted({detail["room"] for pk in offered
                         for detail in baseline_facts[pk]["pool_details"].values()
                         if original_rooms.get(detail["room"]) == "confirmed"})
    if len(candidates) < room_count:
        raise CommandError("Not enough confirmed rooms supporting baseline proposals.")
    selected = candidates[:room_count]
    phases = {"baseline": baseline}
    for label, rooms in (("partial_room_evidence_loss", selected),
                         ("all_confirmed_room_evidence_loss", [
                             room for room, status in original_rooms.items()
                             if status == "confirmed"
                         ])):
        SemesterRoom.objects.filter(term=term, room__in=rooms).update(status="uncertain")
        _, result, facts, observed = run()
        affected_sections = {pk for pk, fact in baseline_facts.items()
                             if fact["starting_available"] is not None
                             and fact["starting_available"] > 0
                             and facts[pk]["starting_available"] in (None, 0)}
        unsafe = sum(item.get("section_id") in affected_sections
                     for item in result["allocations"].values())
        if unsafe:
            raise CommandError("A proposal used room evidence withheld in this condition.")
        observed.update({
            "room_records_withheld": len(rooms),
            "previously_available_sections_now_blocked": len(affected_sections),
            "baseline_proposals_in_now_blocked_sections": sum(
                item.get("section_id") in affected_sections
                for item in baseline_result["allocations"].values()),
            "new_proposals_in_now_blocked_sections": unsafe,
            "affected_baseline_proposals_rerouted": sum(
                original.get("section_id") in affected_sections
                and result["allocations"][key].get("section_id") is not None
                for key, original in baseline_result["allocations"].items()),
            "affected_baseline_proposals_now_review": sum(
                original.get("section_id") in affected_sections
                and result["allocations"][key].get("section_id") is None
                for key, original in baseline_result["allocations"].items()),
            "excluded_from_balance": "Unverified/zero-capacity resources are not comparable; "
            "a smaller spread under missing evidence is not a balance improvement.",
        })
        phases[label] = observed
        for room, status in original_rooms.items():
            SemesterRoom.objects.filter(term=term, room=room).update(status=status)
    _, recovered_result, _, recovered = run()
    phases["restored_original_evidence"] = recovered
    if recovered_result["allocations"] != baseline_result["allocations"]:
        raise CommandError("Restoring room evidence did not recover the original placements.")
    if department_state(term, demo_tree._roster(term)) != before:
        raise CommandError("The audit changed department decisions or registrations.")
    if dict(term.setup_rooms.values_list("room", "status")) != original_rooms:
        raise CommandError("Original room statuses were not restored.")
    return {
        "experiment": "Withhold confirmed room evidence, then restore exact original statuses",
        "selection": "First sorted confirmed room names supporting baseline new proposals",
        "partial_room_count": room_count,
        "phases": phases,
        "controls": {"full_tree_then_allocator": True, "tree_and_features_unchanged": True,
                     "policy_unchanged": True, "department_state_unchanged": True,
                     "original_placements_recovered": True, "transaction_rolled_back": True},
        "source_revision": pr70.REVISION, "fitted_model_sha256": pr70.FITTED_SHA256,
        "capacity_policy": pr70.CAPACITY_POLICY,
        "limits": [
            "Controlled evidence loss in a retrospective replay, not observed defect prevalence.",
            "The tree inputs stay frozen; the downstream physical guard faces missing room facts.",
            "Existing registrations are not extra-seat proposals or academic eligibility checks.",
            "Restoration is a controlled intervention, not a recorded staff correction.",
            "No professor approval or live-university availability is established by this audit.",
        ],
    }


class Command(BaseCommand):
    help = "Measure missing room evidence; disposable DEBUG snapshot only; always roll back."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--prepared-inputs", required=True, type=Path)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)
        parser.add_argument("--rooms", type=int, default=10)

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG or not 1 <= options["rooms"] <= 20:
            raise CommandError("Use a disposable DEBUG copy and between 1 and 20 rooms.")
        if options["output"].exists():
            raise CommandError("Choose a new output path.")
        try:
            term = Term.objects.get(code=options["term"])
            prepared = json.loads(options["prepared_inputs"].read_bytes())
            if (prepared.get("term") != term.code
                    or prepared.get("allocator_revision") != pr70.REVISION
                    or prepared.get("fitted_artifact_sha256") != pr70.FITTED_SHA256
                    or prepared.get("artifact_sha256") != hashlib.sha256(
                        demo_tree.ARTIFACT.read_bytes().replace(b"\r\n", b"\n")).hexdigest()):
                raise CommandError("Inputs are not paired with the frozen release.")
            with options["department_decisions"].open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            department = {row["request_id"]: row for row in rows}
            if len(department) != len(rows):
                raise CommandError("Duplicate department request identities.")
            report = experiment(term, department, prepared, options["rooms"])
            report["input_sha256"] = hashlib.sha256(
                options["prepared_inputs"].read_bytes()).hexdigest()
            report["experiment_source_sha256"] = hashlib.sha256(
                Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            options["output"].parent.mkdir(parents=True, exist_ok=True)
            options["output"].write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            transaction.set_rollback(True)
        except (Term.DoesNotExist, OSError, KeyError, ValueError, services.WorkflowError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps({phase: data["summary"] for phase, data in
                                     report["phases"].items()}, indent=2))

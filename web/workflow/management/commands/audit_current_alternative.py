"""Compare a declared manual-rule substitute with the full frozen ML system."""

import csv
import hashlib
import json
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow import demo_tree, manual_baseline, pr70, services
from workflow.application_evidence import audit_timetables, paired_student_interval, summarize
from workflow.management.commands.audit_pipeline_evidence import department_state
from workflow.physical_capacity import ledger


def audit(term, prepared, department):
    roster = demo_tree._roster(term)
    if set(roster) != set(prepared["requests"]) or set(roster) - set(department):
        raise CommandError("The paired cohort and department outcomes do not match.")
    before = department_state(term, roster)
    facts = ledger(term, replay=True)
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    started = time.perf_counter()
    model = pr70.build(term, roster, artifact, prepared,
                       existing_reviews={}, existing_recommendations={})
    model_seconds = time.perf_counter() - started
    model_summary, model_rows = summarize(term, roster, model, department, facts)
    comparisons = {}
    for policy in manual_baseline.POLICIES:
        started = time.perf_counter()
        result = manual_baseline.build(term, roster, policy=policy)
        seconds = time.perf_counter() - started
        summary, rows = summarize(term, roster, result, department, facts)
        comparisons[policy] = {
            "summary": summary, "timetable_checks": audit_timetables(term, roster, result),
            "observed_build_seconds": round(seconds, 4),
            "model_minus_rule_offer_rate": paired_student_interval(model_rows, rows),
            "model_only_supported": sum(a["offered"] and not b["offered"]
                                        for a, b in zip(model_rows, rows, strict=True)),
            "rule_only_supported": sum(b["offered"] and not a["offered"]
                                       for a, b in zip(model_rows, rows, strict=True)),
        }
    if department_state(term, roster) != before:
        raise CommandError("The comparison changed department state.")
    return {
        "comparison": "Full frozen tree plus downstream allocator versus manual-rule substitute",
        "primary_rule_declared_before_run": manual_baseline.POLICIES[0],
        "model": {"summary": model_summary, "observed_build_seconds": round(model_seconds, 4),
                  "timetable_checks": audit_timetables(term, roster, model)},
        "rules": comparisons,
        "recorded_department": {
            "grants": sum(d["outcome"].startswith("placed")
                          for ref, d in department.items() if ref in roster),
            "scope": "Historical reference; not equal-information ground truth",
        },
        "controls": {
            "same_requests_and_student_groups": True, "same_snapshot_and_physical_ledger": True,
            "same_schedule_resolution_and_overlap_checks": True,
            "same_standing_floor_and_recorded_academic_guards": True,
            "same_existing_registration_confirmation": True,
            "same_other_section_proposal_scope": True,
            "all_proposals_require_staff_review": True,
            "historical_outcomes_used_to_select_rule": False,
            "parameters_tuned_after_results": False, "department_state_unchanged": True,
        },
        "source_revision": pr70.REVISION, "fitted_model_sha256": pr70.FITTED_SHA256,
        "capacity_policy": pr70.CAPACITY_POLICY,
        "limits": [
            "A justified manual-rule substitute, not a simulation of actual staff judgment.",
            "Actual staff had academic and coordination evidence unavailable to this replay.",
            "Same available inputs; the rule uses direct fields and no learned feature splits.",
            "Rule uses a single greedy pass; ML uses a joint solver with a 180-second timeout.",
            "The simple rule is not the project's allocator operating without its tree.",
            "Historical outcomes are evaluation labels only; no baseline training or tuning.",
            "No measured staff-time savings, academic correctness or prospective superiority.",
        ],
    }


class Command(BaseCommand):
    help = "Read-only paired comparison of a simple manual rule and the full ML pipeline."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--prepared-inputs", required=True, type=Path)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    @transaction.atomic
    def handle(self, *args, **options):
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
            report = audit(term, prepared, department)
            report["source_sha256"] = {
                "paired_inputs": hashlib.sha256(
                    options["prepared_inputs"].read_bytes()).hexdigest(),
                "department_outcomes": hashlib.sha256(
                    options["department_decisions"].read_bytes()).hexdigest(),
                "manual_rule": hashlib.sha256(Path(manual_baseline.__file__).read_bytes().replace(
                    b"\r\n", b"\n")).hexdigest(),
                "audit": hashlib.sha256(Path(__file__).read_bytes().replace(
                    b"\r\n", b"\n")).hexdigest(),
            }
            options["output"].parent.mkdir(parents=True, exist_ok=True)
            options["output"].write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            transaction.set_rollback(True)
        except (Term.DoesNotExist, OSError, KeyError, ValueError, services.WorkflowError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps({"model": report["model"]["summary"], **{
            name: row["summary"] for name, row in report["rules"].items()}}, indent=2))

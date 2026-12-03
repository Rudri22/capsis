"""Controlled missing-preference experiment on a disposable development snapshot."""

import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Request, Term
from workflow import demo_tree, pr70, services
from workflow.application_evidence import audit_timetables, summarize
from workflow.management.commands.audit_pipeline_evidence import department_state
from workflow.physical_capacity import ledger
from workflow.setup_models import StudentSubmission


def experiment(term, department, prepared, count):
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    original_state = department_state(term, demo_tree._roster(term))

    def run():
        roster = demo_tree._roster(term)
        if set(roster) != set(prepared["requests"]) or set(roster) - set(department):
            raise CommandError("Prepared inputs, department outcomes and cohort do not match.")
        result = pr70.build(term, roster, artifact, prepared,
                            existing_reviews={}, existing_recommendations={})
        summary, _ = summarize(term, roster, result, department, ledger(term, replay=True))
        return roster, result, summary, audit_timetables(term, roster, result)

    roster, initial, baseline, baseline_safety = run()
    selected, courses = {}, set()
    for _reference, row in sorted(roster.items(), key=lambda item: (item[1].course.code, item[0])):
        submission = StudentSubmission.objects.filter(request=row).first()
        answers = submission.answers if submission else []
        any_section = any(a.get("id") == "any_section" and a.get("value") == "yes"
                          for a in answers)
        if (row.course.code in courses or any_section or not services.preferred_section_ids(row)
                or initial["allocations"][str(row.pk)].get("section_id") is None):
            continue
        selected[row.pk] = {"section_id": row.requested_section_id,
                            "submission_id": submission.pk if submission else None,
                            "answers": copy.deepcopy(answers)}
        courses.add(row.course.code)
        if len(selected) == count:
            break
    if len(selected) != count:
        raise CommandError("Not enough distinct-course, explicitly preferred baseline offers.")
    for pk, original in selected.items():
        Request.objects.filter(pk=pk).update(requested_section=None)
        if original["submission_id"]:
            StudentSubmission.objects.filter(pk=original["submission_id"]).update(
                answers=[a for a in original["answers"] if a.get("id") != "preferred_sections"])
    _, impaired, fault, fault_safety = run()
    for pk, original in selected.items():
        Request.objects.filter(pk=pk).update(requested_section_id=original["section_id"])
        if original["submission_id"]:
            StudentSubmission.objects.filter(pk=original["submission_id"]).update(
                answers=original["answers"])
    _, restored_result, restored, restored_safety = run()
    for pk, original in selected.items():
        if Request.objects.get(pk=pk).requested_section_id != original["section_id"]:
            raise CommandError("The original request preference was not restored.")
        if original["submission_id"] and StudentSubmission.objects.get(
            pk=original["submission_id"]
        ).answers != original["answers"]:
            raise CommandError("The original submission was not restored.")
    if department_state(term, demo_tree._roster(term)) != original_state:
        raise CommandError("The experiment changed department state.")
    direct = {}
    for name, result in (("baseline", initial), ("missing_preferences", impaired),
                         ("restored_original_preferences", restored_result)):
        items = [result["allocations"][str(pk)] for pk in selected]
        direct[name] = {
            "new_suggestions": sum(item.get("section_id") is not None for item in items),
            "review_reasons": dict(Counter(item.get("review", "") for item in items
                                           if item.get("section_id") is None)),
        }
    return {
        "experiment": "Remove known preferences, then restore exact recorded values",
        "cases": count, "distinct_courses": sorted(courses),
        "selection": "First baseline new offer with known preferences per course, in sorted order",
        "controls": {"tree_weights_changed": False, "policy_changed": False,
                     "department_state_unchanged": True, "transaction_rolled_back": True,
                     "student_consent_inferred": False},
        "selected_case_outcomes": direct,
        "whole_cohort": {"baseline": baseline, "missing_preferences": fault,
                         "restored_original_preferences": restored},
        "timetable_checks": {"baseline": baseline_safety, "missing_preferences": fault_safety,
                             "restored_original_preferences": restored_safety},
        "source_revision": pr70.REVISION, "fitted_model_sha256": pr70.FITTED_SHA256,
        "capacity_policy": pr70.CAPACITY_POLICY,
        "limits": [
            "Synthetic data-loss intervention in real cases; not observed missing-data prevalence.",
            "Restoring recorded values is simulated staff correction, not a recorded staff action.",
            "All phases use the full frozen tree-to-allocator system; no retraining or tuning.",
            "Existing source-missing cases still require actual staff/student evidence.",
            "This development diagnostic does not claim a new untouched accuracy test.",
        ],
    }


class Command(BaseCommand):
    help = "Fault injection and recovery; use only on a disposable development database copy."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--prepared-inputs", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)
        parser.add_argument("--cases", type=int, default=10)

    @transaction.atomic
    def handle(self, *args, **options):
        import csv

        if not settings.DEBUG or not 1 <= options["cases"] <= 20:
            raise CommandError("Use a disposable DEBUG database copy and between 1 and 20 cases.")
        if options["output"].exists():
            raise CommandError("Choose a new output path.")
        try:
            term = Term.objects.get(code=options["term"])
            paired = json.loads(options["prepared_inputs"].read_bytes())
            if (paired.get("artifact_sha256") != hashlib.sha256(
                demo_tree.ARTIFACT.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest() or paired.get("term") != term.code
                    or paired.get("allocator_revision") != pr70.REVISION
                    or paired.get("fitted_artifact_sha256") != pr70.FITTED_SHA256):
                raise CommandError("Inputs are not paired with the frozen model release.")
            with options["department_decisions"].open(encoding="utf-8-sig", newline="") as stream:
                rows = list(csv.DictReader(stream))
            department = {row["request_id"]: row for row in rows}
            if len(department) != len(rows):
                raise CommandError("Department outcomes contain duplicate request identities.")
            report = experiment(term, department, paired, options["cases"])
            report["input_sha256"] = hashlib.sha256(
                options["prepared_inputs"].read_bytes()).hexdigest()
            report["experiment_source_sha256"] = hashlib.sha256(
                Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            options["output"].parent.mkdir(parents=True, exist_ok=True)
            options["output"].write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            transaction.set_rollback(True)
        except (Term.DoesNotExist, OSError, KeyError, ValueError, services.WorkflowError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(report["selected_case_outcomes"], indent=2))

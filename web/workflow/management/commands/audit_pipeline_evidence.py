"""Descriptive evidence for the complete tree-to-allocator pipeline, never deployment."""

import csv
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Student, Term
from workflow import demo_tree, pr70, services
from workflow.application_evidence import grouped_outcomes, paired_student_interval, summarize
from workflow.physical_capacity import ledger


def department_state(term, roster):
    students = {row.student_id for row in roster.values()}
    return {
        "audit_count": term.audit_set.count(),
        "requests": list(term.requests.order_by("pk").values_list("pk", "granted_section_id",
                                                                "status")),
        "registrations": list(Student.current_sections.through.objects.filter(
            student_id__in=students).order_by("student_id", "section_id").values_list(
                "student_id", "section_id")),
    }


def audit(term, department_path, output):
    if output.exists():
        raise CommandError("Choose a new output directory.")
    roster = demo_tree._roster(term)
    if not roster:
        raise CommandError("No verified comparison cohort is linked to this semester.")
    with department_path.open(encoding="utf-8-sig", newline="") as stream:
        decisions = list(csv.DictReader(stream))
    department = {row["request_id"]: row for row in decisions}
    if len(department) != len(decisions) or set(roster) - set(department):
        raise CommandError("Department outcomes are duplicated or missing cohort requests.")
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    prepared = json.loads(demo_tree.PREPARED_INPUTS.read_bytes())
    if set(prepared["requests"]) != set(roster):
        raise CommandError("Prepared inputs and the comparison cohort do not match.")
    before = department_state(term, roster)
    facts = ledger(term, replay=True)
    started = time.perf_counter()
    result = pr70.build(term, roster, artifact, prepared, existing_reviews={},
                        existing_recommendations={})
    elapsed = time.perf_counter() - started
    summary, rows = summarize(term, roster, result, department, facts)
    summary["observed_build_seconds"] = round(elapsed, 4)
    department_rows = [{"student": row["student"], "offered": row["department_accepted"]}
                       for row in rows]
    if department_state(term, roster) != before:
        raise CommandError("The offline audit attempted to modify department state.")
    report = {
        "term": term.code, "source_revision": pr70.REVISION,
        "fitted_model_sha256": pr70.FITTED_SHA256, "capacity_policy": pr70.CAPACITY_POLICY,
        "controls": {
            "complete_tree_allocator_pipeline": True,
            "solver_process_timeout_seconds": 180,
            "department_state_unchanged": True, "model_deployed": False,
        },
        "source_sha256": {
            "department_outcomes": hashlib.sha256(department_path.read_bytes()).hexdigest(),
            "prepared_inputs": hashlib.sha256(demo_tree.PREPARED_INPUTS.read_bytes()).hexdigest(),
            "tree_json": hashlib.sha256(demo_tree.ARTIFACT.read_bytes()).hexdigest(),
        },
        "audit_source_sha256": {
            path.name: hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for path in (Path(__file__), Path(__file__).parents[2] / "application_evidence.py")
        },
        "summary": {"tree_allocator": summary,
                    "recorded_department": {
                        "requests": len(roster),
                        "accepted_in_course": sum(row["department_accepted"] for row in rows),
                        "outcomes": dict(Counter(
                            department[reference]["outcome"] for reference in roster)),
                    }},
        "pipeline_minus_department_offer_rate": paired_student_interval(rows, department_rows),
        "descriptive_group_outcomes": grouped_outcomes(rows),
        "limits": [
            "Retrospective inspected cohort and reconstructed starting enrollment.",
            "Historical department outcomes are observational; inputs and constraints may differ.",
            "Build times are single observations, not production latency or measured staff time.",
            "Bootstrap intervals describe this cohort, not a fresh future-semester test.",
            "Subgroup differences are descriptive; eligibility and course mix may explain them.",
            "All suggestions still require department review. No automatic model replacement.",
        ],
    }
    output.mkdir(parents=True)
    (output / "application_evidence.json").write_text(json.dumps(report, indent=2) + "\n",
                                                       encoding="utf-8")
    return report


class Command(BaseCommand):
    help = "Read-only full-pipeline audit versus recorded department outcomes; no model deployment."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            report = audit(Term.objects.get(code=options["term"]),
                           options["department_decisions"], options["output"])
            transaction.set_rollback(True)
        except (Term.DoesNotExist, OSError, KeyError, ValueError, services.WorkflowError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps(report["summary"], indent=2))

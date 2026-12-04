"""Replay the deployed system and both headline rules on the same private facts."""

import csv
import hashlib
import json
import math
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow import demo_tree, pr70
from workflow.application_evidence import audit_timetables, paired_student_interval, summarize
from workflow.management.commands.audit_pipeline_evidence import department_state
from workflow.management.commands.audit_predictor_baselines import policy_baseline
from workflow.physical_capacity import ledger
from workflow.policy_baseline import NAME as POLICY_NAME
from workflow.requested_only import NAME as REQUESTED_NAME

ROOT = Path(__file__).resolve().parents[4]
SELECTED_NAME = "Decision tree + allocator (ours)"


def fingerprint(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def compare_summary(actual, expected):
    mismatches = []
    for key, value in expected.items():
        if key == "observed_build_seconds":
            continue
        observed = actual.get(key)
        if isinstance(value, float):
            equal = (isinstance(observed, (int, float)) and not isinstance(observed, bool)
                     and math.isclose(observed, value, rel_tol=0, abs_tol=1e-8))
        else:
            equal = type(observed) is type(value) and observed == value
        if not equal:
            mismatches.append(key)
    return mismatches


class Command(BaseCommand):
    help = "Read-only paired headline comparison; no training, pickle, deployment or registrations."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--prepared-inputs", required=True, type=Path)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)

    @transaction.atomic
    def handle(self, *args, **options):
        output = options["output"]
        if output.exists():
            raise CommandError("Choose a new aggregate output path.")
        term = Term.objects.get(code=options["term"])
        roster = demo_tree._roster(term)
        if not roster:
            raise CommandError("The archived cohort is not linked.")
        prepared_path = options["prepared_inputs"]
        prepared = json.loads(prepared_path.read_bytes())
        artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
        if (set(prepared["requests"]) != set(roster) or prepared.get("term") != term.code
                or prepared.get("artifact_sha256") != fingerprint(demo_tree.ARTIFACT)
                or prepared.get("allocator_revision") != pr70.REVISION
                or prepared.get("fitted_artifact_sha256") != pr70.FITTED_SHA256):
            raise CommandError("Prepared inputs do not match the frozen release and cohort.")
        with options["department_decisions"].open(encoding="utf-8-sig", newline="") as stream:
            records = list(csv.DictReader(stream))
        department = {row["request_id"]: row for row in records}
        if len(records) != len(department) or set(roster) - set(department):
            raise CommandError("Department outcomes contain duplicates or missing requests.")
        expected_paths = {
            SELECTED_NAME: ROOT / "final/results/fall/results.json",
            REQUESTED_NAME: ROOT / "final/results/baselines/requested-only.json",
            POLICY_NAME: ROOT / "experiments/model-studies/Retrospective capacity diagnostics"
            / "stronger-standalone-rule.json",
        }
        expected = {}
        for name, path in expected_paths.items():
            saved = json.loads(path.read_bytes())
            expected[name] = (saved["summary"]["tree_allocator"] if name == SELECTED_NAME
                              else saved["predictors"][name]["summary"])
        before = department_state(term, roster)
        facts = ledger(term, replay=True)
        balances, pools = demo_tree.section_balances(term, {}, {})
        arms, rows_by_arm = {}, {}
        for name in (SELECTED_NAME, REQUESTED_NAME, POLICY_NAME):
            if name == SELECTED_NAME:
                result = pr70.build(term, roster, artifact, prepared,
                                    existing_reviews={}, existing_recommendations={})
                allocator_invocations = None  # Read the actual optimizer diagnostics below.
            else:
                _, recipe, result = policy_baseline(
                    term, roster, artifact, prepared, balances, pools,
                    requested_only=name == REQUESTED_NAME)
                allocator_invocations = recipe["allocator_invocations"]
            summary, rows = summarize(term, roster, result, department, facts)
            timetable = audit_timetables(term, roster, result)
            checks = {
                "summary_matches_reviewed_result": not compare_summary(summary, expected[name]),
                "no_added_physical_violations": summary["additional_physical_violations"] == 0,
                "no_known_timetable_clashes": timetable["overlaps_with_supplied_existing_schedule"]
                == timetable["new_suggestion_pair_overlaps"] == 0,
                "classifications_preserved": (
                    result["recommendations"] == result["tree_predictions"]),
                "department_state_unchanged": department_state(term, roster) == before,
            }
            if name != SELECTED_NAME:
                checks["standalone_allocator_invocations_zero"] = allocator_invocations == 0
            arms[name] = {"summary": summary, "timetable_audit": timetable,
                          "optimizer_diagnostics": result.get("optimizer_diagnostics", {}),
                          "checks": checks,
                          "mismatched_summary_fields": compare_summary(summary, expected[name])}
            rows_by_arm[name] = rows
            self.stdout.write(name + ": " + str(summary["offers_or_confirmations"]) + " supported")
        report = {
            "term": term.code, "requests": len(roster),
            "allocation_policy": pr70.ALLOCATION_POLICY, "capacity_policy": pr70.CAPACITY_POLICY,
            "fitted_tree_sha256": pr70.FITTED_SHA256, "arms": arms,
            "paired_access_selected_minus_comparator": {
                name: paired_student_interval(rows_by_arm[SELECTED_NAME], rows_by_arm[name])
                for name in (REQUESTED_NAME, POLICY_NAME)},
            "all_checks_passed": all(all(arm["checks"].values()) for arm in arms.values()),
            "input_sha256": {
                "prepared_inputs": hashlib.sha256(prepared_path.read_bytes()).hexdigest(),
                "department_outcomes": hashlib.sha256(
                    options["department_decisions"].read_bytes()).hexdigest()},
            "source_sha256_normalized": {
                "audit_operational_comparison.py": fingerprint(Path(__file__)),
                "tree_json": fingerprint(demo_tree.ARTIFACT),
                "pr70.py": fingerprint(Path(pr70.__file__))},
            "expected_report_sha256_normalized": {
                name: fingerprint(path) for name, path in expected_paths.items()},
            "scope": "Recomputed headline operational comparison on the same retrospective facts. "
                     "Does not refit the forest/boosting suite or establish a new blind test.",
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        transaction.set_rollback(True)
        if not report["all_checks_passed"]:
            raise CommandError("Headline comparison differs; preserve its report and inspect it.")

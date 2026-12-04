"""Compare upstream predictors through the same downstream assignment policy."""

import hashlib
import json
import statistics
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Term
from workflow import demo_tree, pr70
from workflow.application_evidence import audit_timetables, paired_student_interval, summarize
from workflow.management.commands.audit_pipeline_evidence import department_state
from workflow.physical_capacity import ledger
from workflow.policy_baseline import NAME as POLICY_NAME
from workflow.policy_baseline import route
from workflow.requested_only import NAME as REQUESTED_ONLY_NAME
from workflow.requested_only import route as requested_only_route


def policy_baseline(term, roster, artifact, prepared, balances, pools, *, requested_only=False):
    """Construct the control from raw common-adapter facts without scoring the tree."""
    captured = {}

    def capture(*args, **kwargs):
        captured.update(json.loads(kwargs["input"]))
        return SimpleNamespace(returncode=0, stdout='{"proposals":[],"staff_review":{}}')

    with patch.object(demo_tree, "explain", side_effect=lambda *_: ("new section", [])), \
            patch.object(demo_tree, "explanation_bullets", return_value=[]), \
            patch.object(demo_tree, "section_balances", return_value=(balances, pools)), \
            patch.object(pr70.subprocess, "run", side_effect=capture):
        preflight = pr70.build(term, roster, artifact, prepared,
                              existing_reviews={}, existing_recommendations={})
    router = requested_only_route if requested_only else route
    routed = router(captured) if captured else {"predictions": {}, "provisional_witness": {}}
    sections = {section.crn: section for section in term.sections.all()}
    mapping = {}
    for ref, request in roster.items():
        key = str(request.pk)
        existing = "already appears in the uploaded timetable" in preflight["allocations"][
            key].get("review", "")
        mapping[ref] = ("requested section" if existing else
                        routed["predictions"].get(key, "new section"))
        preflight["recommendations"][key] = mapping[ref]
        preflight["tree_predictions"][key] = mapping[ref]
        if key in routed["provisional_witness"]:
            selected = sections[routed["provisional_witness"][key]]
            preflight["allocations"][key] = {"section_id": selected.pk, "review": ""}
        elif key in routed["predictions"]:
            preflight["allocations"][key]["review"] = (
                "No remaining verified feasible section under the standalone rule; staff review.")
    preflight["optimizer_diagnostics"] = {"optimal": None, "allocator_invocations": 0}
    source = "requested_only.py" if requested_only else "policy_baseline.py"
    protocol = ("requested-only-baseline-protocol.txt" if requested_only
                else "policy-baseline-protocol.txt")
    return mapping, {"version": ("requested-only-first-come-v1" if requested_only
                                 else "current-state-greedy-routing-v1"),
                     "fitted_parameters": False, "uses_tree_features_or_predictions": False,
                     "uses_department_outcomes": False,
                     "allocator_invocations": 0,
                     "allows_unrequested_alternatives": not requested_only,
                     "comparison_role": "Naive reference" if requested_only else "Stronger control",
                     "assignment": "Direct greedy witness; no joint optimizer called",
                     "provisional_witness_count": len(routed["provisional_witness"]),
                     "source_sha256_normalized": hashlib.sha256((
                         Path(__file__).resolve().parents[2] / source
                     ).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                     "protocol_sha256_normalized": hashlib.sha256((
                         Path(__file__).resolve().parents[4] / "docs" / protocol
                     ).read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
                     "chronology": "Routing code frozen before first run; Fall already inspected"
                     }, preflight


class Command(BaseCommand):
    help = "Read-only comparison of predictor + allocator pipelines; no model deployment."

    def add_arguments(self, parser):
        parser.add_argument("--term", required=True)
        parser.add_argument("--predictions", required=True, type=Path)
        parser.add_argument("--prepared-inputs", required=True, type=Path)
        parser.add_argument("--department-decisions", required=True, type=Path)
        parser.add_argument("--expected-system-report", required=True, type=Path)
        parser.add_argument("--output", required=True, type=Path)
        parser.add_argument("--deterministic-only", action="store_true")
        rules = parser.add_mutually_exclusive_group()
        rules.add_argument("--include-policy-rule", action="store_true",
                           help="Replay the stronger historical rule without an allocator")
        rules.add_argument("--include-requested-only-rule", action="store_true",
                           help="Evaluate the naive requested-only reference, without an allocator")

    @transaction.atomic
    def handle(self, *args, **options):
        import csv

        if options["output"].exists():
            raise CommandError("Choose a new aggregate output path")
        term = Term.objects.get(code=options["term"])
        roster = demo_tree._roster(term)
        predictions = json.loads(options["predictions"].read_bytes())
        prepared = json.loads(options["prepared_inputs"].read_bytes())
        artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
        expected = json.loads(options["expected_system_report"].read_bytes())
        if (set(predictions["cohort"]) != set(roster)
                or set(prepared["requests"]) != set(roster)
                or predictions["selected_inputs"] != artifact["input_columns"]
                or prepared.get("term") != term.code
                or prepared.get("fitted_artifact_sha256") != pr70.FITTED_SHA256
                or expected.get("allocation_policy") != pr70.ALLOCATION_POLICY):
            raise CommandError("Comparison is not paired with the current frozen release/cohort")
        with options["department_decisions"].open(encoding="utf-8-sig", newline="") as stream:
            department = {r["request_id"]: r for r in csv.DictReader(stream)}
        before = department_state(term, roster)
        facts = ledger(term, replay=True)
        balances, pools = demo_tree.section_balances(term, {}, {})
        policy_recipe = None
        policy_name = REQUESTED_ONLY_NAME if options["include_requested_only_rule"] else POLICY_NAME
        if options["include_policy_rule"] or options["include_requested_only_rule"]:
            policy_mapping, policy_recipe, standalone_result = policy_baseline(
                term, roster, artifact, prepared, balances, pools,
                requested_only=options["include_requested_only_rule"])
            predictions["predictions"][policy_name] = [policy_mapping[ref]
                                                       for ref in predictions["cohort"]]
            predictions["recipes"][policy_name] = policy_recipe
            predictions["category_correct"][policy_name] = sum(
                prediction == truth for prediction, truth in zip(
                    predictions["predictions"][policy_name], predictions["truth"], strict=True))
            if options["include_requested_only_rule"]:
                # Its unresolved route is a handoff, not a four-class staff prediction.
                predictions["category_correct"][policy_name] = None
        results, paired_access, case_outcomes, ours = {}, {}, {}, None
        for name, values in predictions["predictions"].items():
            if options["deterministic_only"] and name.startswith("Training-frequency random"):
                continue
            if len(values) != len(roster) or set(values) - {
                    "requested section", "another section", "new section", "rejected"}:
                raise CommandError("Unknown or incomplete predictor categories")
            mapping = dict(zip(predictions["cohort"], values, strict=True))
            if name == "Decision tree + allocator (ours)":
                native = {ref: demo_tree.explain(prepared["requests"][ref]["features"], artifact)[0]
                          for ref in roster}
                if native != mapping:
                    raise CommandError("Our predictions differ from the frozen deployed tree")
            if name == policy_name:
                result = standalone_result
            else:
                order = iter(mapping[ref] for ref in roster)
                with patch.object(demo_tree, "explain", side_effect=lambda *_, order=order: (
                        next(order), [])), \
                        patch.object(demo_tree, "explanation_bullets", return_value=[]), \
                        patch.object(demo_tree, "section_balances", return_value=(balances, pools)):
                    result = pr70.build(term, roster, artifact, prepared,
                                        existing_reviews={}, existing_recommendations={})
            if result["recommendations"] != result["tree_predictions"]:
                raise CommandError("Assignment changed a predictor classification")
            summary, rows = summarize(term, roster, result, department, facts)
            case_outcomes[name] = rows
            timetable = audit_timetables(term, roster, result)
            if (timetable["overlaps_with_supplied_existing_schedule"]
                    or timetable["new_suggestion_pair_overlaps"]):
                raise CommandError("An assignment contains a known timetable conflict")
            if name == "Decision tree + allocator (ours)":
                ours = rows
                for field, value in expected["summary"]["tree_allocator"].items():
                    if field != "observed_build_seconds" and summary[field] != value:
                        raise CommandError("Our complete-system result did not reproduce: " + field)
            elif ours is not None:
                paired_access[name] = paired_student_interval(ours, rows)
            results[name] = {"category_correct": predictions["category_correct"][name],
                             "summary": summary, "timetable_audit": timetable,
                             "optimizer_optimal": result["optimizer_diagnostics"].get("optimal")}
            self.stdout.write(name + ": " + str(summary["offers_or_confirmations"]) +
                              " supported; " + str(summary["unresolved_reviews"]) + " reviews")
        if department_state(term, roster) != before:
            raise CommandError("The comparison modified department state")
        random = [v for name, v in results.items() if name.startswith("Training-frequency random")]
        fields = ("offers_or_confirmations", "unresolved_reviews",
                  "exact_department_crn_matches", "projected_room_fill_spread_pp")
        random_summary = {field: {
            "mean": statistics.mean(v["summary"][field] for v in random),
            "min": min(v["summary"][field] for v in random),
            "max": max(v["summary"][field] for v in random),
        } for field in fields} if random else {}
        report = {"term": term.code, "requests": len(roster),
                  "allocation_policy": pr70.ALLOCATION_POLICY,
                  "capacity_policy": pr70.CAPACITY_POLICY,
                  "fitted_tree_sha256": pr70.FITTED_SHA256,
                  "controls": {"same_downstream_allocator_and_safety_checks":
                               not bool(policy_recipe),
                               "same_safety_audits": True,
                               "standalone_rule_uses_no_allocator": bool(policy_recipe),
                               "same_roster_snapshot_preferences_timetables": True,
                               "predictor_classifications_preserved": True,
                               "deployed_tree_not_refitted_or_replaced": True,
                               "ours_reproduces_current_saved_report": True,
                               "department_state_unchanged": True},
                  "predictors": results, "random_20_seed_summary": random_summary,
                  "paired_course_access_ours_minus_comparator": paired_access,
                  "matched_information_comparison": (
                      {"reference": "Three-input learned tree control + allocator",
                       "comparator": "Capacity rule + allocator",
                       **paired_student_interval(
                           case_outcomes["Three-input learned tree control + allocator"],
                           case_outcomes["Capacity rule + allocator"])}
                      if {"Three-input learned tree control + allocator",
                          "Capacity rule + allocator"} <= case_outcomes.keys() else None),
                  "predictor_recipes": predictions["recipes"],
                  "training_environment": predictions["sklearn_version"],
                  "prediction_file_sha256": hashlib.sha256(
                      options["predictions"].read_bytes()).hexdigest(),
                  "preparation_sources_sha256": {
                      Path(k).name: v for k, v in predictions["source_sha256"].items()},
                  "operational_policy_control": policy_recipe,
                  "limits": predictions["limits"] + [
                      "Classification agreement and allocated CRN agreement are different metrics.",
                      "Staff reviews are unresolved, not counted as automatic correct rejections.",
                      "No prospective selection, labor-saving or academic correctness claim."]}
        options["output"].parent.mkdir(parents=True, exist_ok=True)
        options["output"].write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        transaction.set_rollback(True)

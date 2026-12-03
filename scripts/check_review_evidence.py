"""Check public evidence consistency and pinned runtime hashes; does not award grades."""

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def fingerprint(path):
    return hashlib.sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check():
    index = read("docs/final-review.json")
    checks = {"all_thirteen_criteria": [row["id"] for row in index["criteria"]]
              == list(range(1, 14)) and all(
                  row.get("achievement") and row.get("why_it_matters")
                  for row in index["criteria"])}
    evidence = {path for row in index["criteria"] for path in row["evidence"]}
    checks["all_evidence_paths_exist"] = all(
        (ROOT / path).resolve().is_relative_to(ROOT) and (ROOT / path).is_file()
        for path in evidence)
    checks["no_grade_awarded"] = index["rubric"]["awarded_score"] is None
    model = read("web/workflow/model_artifacts/pr70_tree.json")
    checks["ten_inputs_no_estimated_openings"] = (
        len(model["input_columns"]) == 10 and "estimated_openings" not in model["input_columns"])
    split = read("docs/data-split-audit.json")
    checks["disjoint_fitting_requests"] = split["request_overlap_between_training_and_fall"] == 0
    checks["candidate_folds_student_grouped"] = all(
        row["student_overlap"] == 0 for row in split["candidate_grouped_validation"])
    reproduction = read("docs/reviewer-clean-reproduction.json")
    checks["clean_reproduction_matches"] = reproduction["matched_expected_results"] and all(
        reproduction["checks"].values())
    checks["runtime_still_matches_clean_receipt"] = all(
        fingerprint(path) == digest for path, digest in reproduction["runtime_sha256"].items())
    ui = read("docs/criterion10-ui-receipt.json")
    checks["browser_task_stored_state"] = ui["all_checks_passed"] and all(ui["checks"].values())
    checks["manual_substitute_removed"] = all(not (ROOT / path).exists() for path in (
        "web/workflow/manual_baseline.py",
        "web/workflow/management/commands/audit_current_alternative.py",
        "docs/criterion3-current-alternative-results.json"))
    current = read("docs/allocation-policy-evidence.json")
    checks["tree_classifications_preserved"] = current["controls"].get(
        "tree_classifications_preserved", False)
    constraint = read("docs/criterion8-constraint-results.json")
    checks["constraint_source_matches"] = constraint["experiment_source_sha256"] == fingerprint(
        "web/workflow/management/commands/audit_operating_constraint.py")
    phases = list(constraint["phases"].values())
    checks["constraint_loss_and_recovery"] = (
        phases[0]["summary"] == phases[-1]["summary"]
        and phases[1]["summary"]["offers_or_confirmations"]
        <= phases[0]["summary"]["offers_or_confirmations"])
    checks["all_room_loss_no_new_seats"] = constraint["phases"][
        "all_confirmed_room_evidence_loss"]["summary"]["new_seat_suggestions"] == 0
    fault = read("docs/failure-recovery-audit.json")
    recovery = list(fault["whole_cohort"].values())
    checks["preference_failure_recovers"] = (
        recovery[0] == recovery[-1]
        and recovery[1]["offers_or_confirmations"] < recovery[0]["offers_or_confirmations"])
    checks["failure_source_matches"] = fault["experiment_source_sha256"] == fingerprint(
        "web/workflow/management/commands/audit_failure_recovery.py")
    baseline_summaries = [constraint["phases"]["baseline"]["summary"],
                          fault["whole_cohort"]["baseline"],
                          reproduction["summary"]["tree_allocator"]]
    expected = {key: value for key, value in current["summary"]["tree_allocator"].items()
                if key in {"requests", "students", "offers_or_confirmations",
                           "new_seat_suggestions", "existing_confirmations",
                           "unresolved_reviews", "exact_department_crn_matches"}}
    checks["main_result_consistent_across_receipts"] = all(
        all(summary[key] == value for key, value in expected.items())
        for summary in baseline_summaries)
    return {"scope": "Public evidence integrity and consistency, not a new model evaluation or grade",
            "reviewed_code": index["reviewed_code"], "checks": checks,
            "all_checks_passed": all(checks.values()),
            "evidence_sha256": {path: fingerprint(path) for path in sorted(evidence)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = check()
    if args.output:
        if args.output.exists():
            raise SystemExit("Choose a new receipt path")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"checks": result["checks"],
                      "all_checks_passed": result["all_checks_passed"]}, indent=2))
    if not result["all_checks_passed"]:
        raise SystemExit("Review evidence check failed")


if __name__ == "__main__":
    main()

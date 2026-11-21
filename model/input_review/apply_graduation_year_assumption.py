"""Export the original 34 inputs plus the department-rule academic-year field."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import joblib
import pandas as pd

WORK = Path(__file__).resolve().parent
MODEL = WORK.parent
sys.path.insert(0, str(MODEL))

from capsis_model.data import DEV_TERMS  # noqa: E402
from capsis_model.trees import ORDER  # noqa: E402

FIELD = "graduating_this_academic_year"
META = ["student", "term_code", "course", "label_flagged", "decision"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare(source_run, out):
    if out.exists():
        raise ValueError(f"Output already exists: {out}; no files overwritten.")
    manifest_path = source_run / "manifest.json"
    feature_path = source_run / "features.joblib"
    completed_path = source_run / "completed.json"
    if not completed_path.is_file():
        raise ValueError("Source must be the completed frozen development study.")
    setup_path = WORK / "training_setup.json"
    tracked = [manifest_path, feature_path, completed_path, setup_path, Path(__file__).resolve()]
    before = {str(path): sha(path) for path in tracked}
    source = json.loads(manifest_path.read_text(encoding="utf-8"))
    if before[str(feature_path)] != source["features_sha256"]:
        raise ValueError("Frozen source hash mismatch.")
    baseline = source["baseline"]
    if (len(baseline) != 34 or len(set(baseline)) != 34
            or set(baseline) & set(META) or FIELD in baseline):
        raise ValueError("Expected exactly the original 34 inputs, separate from labels/metadata.")
    inputs = baseline + [FIELD]
    setup = json.loads(setup_path.read_text(encoding="utf-8"))
    if (setup["input_columns"][:35] != inputs or setup["input_count"] != len(setup["input_columns"])
            or len(set(setup["input_columns"])) != setup["input_count"]
            or setup["baseline_input_count"] != len(baseline)
            or setup["target_column"] != "decision"):
        raise ValueError("Cumulative training setup and implemented feature export differ.")
    frame = joblib.load(feature_path)
    if (len(frame) != 930 or not frame.index.is_unique or frame.index.isna().any()
            or not frame.term_code.isin(DEV_TERMS).all()):
        raise ValueError("Expected the original 930 development requests only.")
    if (frame.student.isna().any() or frame.student.nunique() != 470
            or not frame.decision.isin(ORDER).all()):
        raise ValueError("Student cohort or department-decision labels differ from the frozen study.")
    review = frame[["student", "term_code", "course", "class_level"]].copy()
    levels = pd.to_numeric(review.class_level, errors="coerce")
    if (review.class_level.notna() & levels.isna()).any():
        raise ValueError("Unexpected nonnumeric standing; review its source first.")
    rules = setup["feature_rules"][FIELD]
    expected_mapping = {"4": 1, "3": 0, "2": 0, "1": 0}
    if rules["source_input"] != "class_level" or rules["mapping"] != expected_mapping or rules["otherwise"] is not None:
        raise ValueError("Unexpected graduation-year rule; reconcile before exporting.")
    e4 = levels.eq(4)
    earlier_year = levels.isin([1, 2, 3])
    covered = e4 | earlier_year
    review["academic_year"] = review.term_code.map(
        lambda term: f"{int(term) // 100 - 1}-{int(term) // 100}"
    )
    review[FIELD] = levels.map({int(k): v for k, v in rules["mapping"].items()}).astype("Int64")
    review["assumption_basis"] = "not_established_by_e4_rule"
    review.loc[covered, "assumption_basis"] = "department_undergraduate_year_rule_clarified_by_karen_2026-11-21"
    # Karen explicitly clarified the negative mapping for earlier undergraduate years.
    if (review.loc[~covered, FIELD].notna().any()
            or not review.loc[e4, FIELD].eq(1).all()
            or not review.loc[earlier_year, FIELD].eq(0).all()):
        raise ValueError("Assumption mapping invariant failed.")
    # Add by the unchanged request index; never merge by student or repeat rows.
    working = frame[META + baseline].copy()
    working[FIELD] = review[FIELD]
    pd.testing.assert_frame_equal(working[baseline], frame[baseline])
    pd.testing.assert_frame_equal(working[META], frame[META])
    if (len(inputs) != 35 or not working.index.equals(frame.index)
            or not working.columns.is_unique):
        raise ValueError("Combined export schema or request alignment changed.")
    if before != {str(path): sha(path) for path in tracked}:
        raise ValueError("Source changed during preparation.")
    counts = {"assumed_yes": int(e4.sum()), "assumed_no": int(earlier_year.sum()),
              "unknown": int((~covered).sum()), "requests": len(review)}
    lines = ["# Original 34 inputs plus academic-year graduation: 35 inputs", "",
             "Source: Karen's report on 21 November 2026 that the department instructs us to assume E4 students graduate that academic year.", "",
             "Karen clarified that earlier undergraduate years E1/E2/E3 are assumed not to graduate that academic year.", "",
             f"Field: {FIELD}",
             "Combined file: working_data.csv. Input list: schema.json -> input_columns.",
             "35 predictors plus request_id, student, term_code, course, label_flagged and decision = 41 CSV columns.",
             "decision is the prediction target. Identifiers, review flags and other metadata are not predictors.",
             f"Request records: {len(review)}; assumed yes: {counts['assumed_yes']}; assumed no: {counts['assumed_no']}; unknown: {counts['unknown']}.", "",
             "E4 means standing during the requested term, using the existing class_level = 4.",
             "E1/E2/E3 map to assumed no. Graduate/PhD, unrecognized and missing standing remain unknown; the undergraduate rule does not cover them.",
             "The academic year belongs to the historical request, not the current calendar year.",
             "This is a department-directed assumption, not an individually verified graduation outcome or a semester-specific claim.",
             "The policy's historical effective dates have not been established. Applying it here records the requested modeling assumption, not proof of historical availability.",
             "The new field is derived entirely from class_level; it supplies no independent information. It is included as input 35 in this review file; no training configuration is changed.",
             "All original 34 predictors and outcomes were checked for exact preservation before export. Existing semester graduation labels and reported student claims are unchanged.",
             "Review dataset only: historical schedule/capacity timing concerns and target uncertainty flags remain. No model trained or scored.", ""]
    out.mkdir(parents=True)
    review.to_csv(out / "graduation_year_assumptions.csv", index=True, index_label="request_id")
    working.to_csv(out / "working_data.csv", index=True, index_label="request_id")
    schema = {"input_columns": inputs, "input_count": len(inputs), "target_column": "decision",
              "metadata_columns": ["request_id"] + [name for name in META if name != "decision"],
              "new_field": {"name": FIELD, "values": {"1": "E4", "0": "E1/E2/E3",
                                                     "blank": "graduate/PhD/unrecognized/missing"},
                            "source": "department_rule_reported_and_clarified_by_karen_2026-11-21"}}
    (out / "schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    receipt = {"field": FIELD, "basis": "department_instruction_reported_by_karen",
               "reported_on": "2026-11-21", "historical_policy_effective_dates_verified": False,
               "mapping": {"E4": 1, "E3": 0, "E2": 0, "E1": 0,
                           "graduate_phd_unrecognized_or_missing": None}, "counts": counts,
               "original_inputs_changed": False, "semester_graduation_labels_changed": False,
               "status": "review_pending_not_training_ready", "inputs": inputs,
               "baseline_inputs": baseline, "input_count": len(inputs), "target": "decision",
               "original_34_values_preserved": True, "original_metadata_and_targets_preserved": True,
               "included_in_combined_review_inputs": True,
               "training_performed": False, "automatically_added_to_training": False,
               "source_sha256_before": before,
               "source_sha256_after": {str(path): sha(path) for path in tracked},
               "output_sha256": {name: sha(out / name) for name in
                                  ("graduation_year_assumptions.csv", "working_data.csv", "schema.json", "report.md")}}
    if receipt["source_sha256_before"] != receipt["source_sha256_after"]:
        raise ValueError("Source changed before finalizing the review.")
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps(counts, indent=2))
    print(f"Combined data: {out / 'working_data.csv'}")
    print(f"Inputs: {len(inputs)} (original 34 + {FIELD}); department decision kept separately as the target.")
    print(f"Report: {out / 'report.md'}")
    print("Original 34 values and targets preserved; no training performed.")
    if setup["input_count"] > 35:
        print("This is the preserved 35-input stage; use prepare_graduation_need.py for proposed feature 36.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path,
                        default=MODEL / "outputs/checklist_retraining/20261120_frozen_main_tree")
    parser.add_argument("--out", type=Path, default=WORK / "outputs/02_graduation_year_with_baseline")
    args = parser.parse_args()
    prepare(args.source_run.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()

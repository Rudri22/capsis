"""Recheck available source comments for all 930 requests under Karen's declaration rule."""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import joblib

WORK = Path(__file__).resolve().parent
MODEL = WORK.parent
sys.path.insert(0, str(MODEL))
sys.path.insert(0, str(MODEL.parent / "pipeline"))

from capsis_model.checklist_inputs import sha256  # noqa: E402
from capsis_model.graduation_comment_rules import (  # noqa: E402
    POLICY,
    assess_source_comment,
    combine_claims,
)
from capsis_model.graduation_need import FEATURE  # noqa: E402
from input_review.inspect_department_comments import inspect  # noqa: E402
from input_review.prepare_graduation_need import prepare, read_csv_text  # noqa: E402


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run(source, frozen, raw_root, out):
    if out.exists():
        raise ValueError(f"Output already exists: {out}; nothing overwritten")
    source_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    for name in ("working_data.csv", "schema.json"):
        if sha256(source / name) != source_manifest["output_sha256"][name]:
            raise ValueError("Frozen 35-input source changed")
    table, original = read_csv_text(source / "working_data.csv")
    if FEATURE in table.columns or table.request_id.duplicated().any():
        raise ValueError("Expected unique requests without feature 36")
    manifest = json.loads((frozen / "manifest.json").read_text(encoding="utf-8"))
    if sha256(frozen / "features.joblib") != manifest["features_sha256"]:
        raise ValueError("Frozen feature snapshot changed")
    frame = joblib.load(frozen / "features.joblib")
    if list(frame.index.astype(str)) != list(table.request_id):
        raise ValueError("Comment scanner and 35-input source request orders differ")
    identity = table.set_index("request_id")
    for field in ("term_code", "student", "course"):
        if list(frame[field].astype(str)) != list(table[field]):
            raise ValueError("Comment scanner and 35-input source identities differ")
    tracked = [source / "working_data.csv", source / "schema.json", frozen / "features.joblib",
               Path(__file__).resolve(), MODEL / "capsis_model/graduation_comment_rules.py"]
    before = {str(path): sha256(path) for path in tracked}
    out.mkdir(parents=True)
    inspect(frozen, raw_root, out / "source_scan")
    comments, _ = read_csv_text(out / "source_scan/all_comments.csv")
    audit, grouped = [], defaultdict(list)
    for number, source_row in enumerate(comments.to_dict(orient="records"), start=1):
        row = {"evidence_id": f"C{number:06d}", **source_row}
        request_id = row["request_id"]
        if not request_id:
            value, reason = "", "unlinked_source_manual_review"
        elif request_id not in identity.index:
            raise ValueError("Comment linked outside the frozen development cohort")
        elif row["term_code"] != identity.at[request_id, "term_code"]:
            raise ValueError("Comment/request term mismatch")
        else:
            value, reason = assess_source_comment(
                row, identity.at[request_id, "course"]
            )
        row.update(comment_claim_value=value, comment_rule_reason=reason,
                   historical_availability="not_independently_verified",
                   policy=POLICY)
        audit.append(row)
        if request_id:
            grouped[request_id].append(row)
    reviews, values = [], []
    for row in table.itertuples(index=False):
        sources = grouped.get(row.request_id, [])
        value, reason = combine_claims([item["comment_claim_value"] for item in sources])
        support = [item for item in sources if item["comment_claim_value"]]
        # A native comment can contradict an earlier statement. Preserve the conflict
        # for review rather than choose whichever answer improves coverage.
        values.append(value)
        reviews.append({"request_id": row.request_id, "term_code": row.term_code,
                        "student": row.student, "course": row.course, FEATURE: value,
                        "label_basis": reason, "policy": POLICY,
                        "linked_source_cells": len(sources),
                        "supporting_evidence_ids": ";".join(item["evidence_id"] for item in support),
                        "training_eligible": "no",
                        "training_blocker": "historical_availability_and_independent_cutoff_unverified"})
    # Keep the stricter existing evidence pipeline intact. Its review export has
    # unknown feature-36 values; comment-based values go in a separate named file.
    prepare(source, out / "timing_guarded_review")
    write_csv(out / "request_comment_review.csv", list(reviews[0]), reviews)
    audit_fields = ["evidence_id", *comments.columns, "comment_claim_value",
                    "comment_rule_reason", "historical_availability", "policy"]
    write_csv(out / "comment_evidence.csv", audit_fields, audit)
    with (out / "comment_labeled_36_review.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(original[0] + [FEATURE])
        writer.writerows(row + [value] for row, value in zip(original[1:], values, strict=True))
    _, emitted = read_csv_text(out / "comment_labeled_36_review.csv")
    if [row[:-1] for row in emitted] != original:
        raise ValueError("Original decoded CSV cells changed")
    counts = Counter(values)
    schema = json.loads((out / "timing_guarded_review/schema.json").read_text(encoding="utf-8"))
    schema["status"] = "comment_labels_pending_manual_and_timing_review"
    schema["review_data_file"] = "comment_labeled_36_review.csv"
    schema["new_field"] = {"name": FEATURE, "policy": POLICY,
                           "comment_yes": counts["1"], "comment_no": counts["0"],
                           "unknown": counts[""], "training_eligible": 0}
    (out / "schema.json").write_text(json.dumps(schema, indent=2), encoding="utf-8")
    linked = sum(bool(grouped.get(rid)) for rid in table.request_id)
    scan_receipt = json.loads((out / "source_scan/manifest.json").read_text(encoding="utf-8"))
    report = ["# Feature 36: source-comment labeling review", "",
              f"Policy: {POLICY}. Karen confirmed declarations are sufficient in this conversation.",
              "No independent department approval document is implied by this attribution.",
              f"Requests: {len(reviews)}. Yes: {counts['1']}; No: {counts['0']}; Unknown: {counts['']}.",
              f"Requests with linked scanned cells/comments: {linked}; without linked cells: {len(reviews) - linked}.",
              "Linked-cell coverage does not establish that every student wrote a comment.",
              "Missing/unlinked/ambiguous comments stay unknown. No labels are propagated between requests.",
              "Automatic suggestions use explicit course-need declarations in original student master Notes.",
              "Staff columns, copies and workbook annotations are retained for manual source review.",
              "Graduates-only restrictions, silence, E4 standing and compulsory-course lists supply no answer.",
              "Provisional pilot answers are not read or propagated. Original targets never choose claim values.",
              "Multiple source cells may repeat one statement. Conflicting known claims stay unknown.", "",
              "## Outputs and timing", "",
              "comment_labeled_36_review.csv preserves all original 35 inputs/targets and appends comment-based values.",
              "request_comment_review.csv records one result per request and supporting evidence IDs.",
              "comment_evidence.csv retains exact source text, workbook/sheet/cell, source classification and rule.",
              "source_scan/coverage.csv records missing workbooks; do not claim full historical source coverage.",
              "All outputs are coordinator-only: source text may contain eventual decisions or mixed authorship.",
              "No comment's historical availability or independent cutoff was authenticated by this run.",
              "Consequently training_eligible is no for all rows, and timing_guarded_review/ retains unknowns.",
              "This is a source-linked review, not a training-ready release. No model is fitted or scored.",
              "Student declarations meet the chosen labeling rule without degree-audit requirements; timing",
              "still needs separate evidence before a value is admitted as a historical model input.", ""]
    (out / "report.md").write_text("\n".join(report), encoding="utf-8")
    after = {str(path): sha256(path) for path in tracked}
    if before != after:
        raise ValueError("Sources changed; discard this incomplete output")
    paths = ["comment_labeled_36_review.csv", "request_comment_review.csv", "comment_evidence.csv",
             "schema.json", "report.md"]
    receipt = {"status": "comment_labels_pending_manual_and_timing_review", "policy": POLICY,
               "requests": len(reviews), "yes": counts["1"], "no": counts["0"], "unknown": counts[""],
               "training_eligible": 0, "training_performed": False,
               "original_csv_cells_preserved": True, "pilot_answers_read": False,
               "source_scan_coverage": scan_receipt["coverage"],
               "source_sha256_before": before, "source_sha256_after": after,
               "output_sha256": {name: sha256(out / name) for name in paths}}
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Comment review: Yes {counts['1']}; No {counts['0']}; Unknown {counts['']}")
    print(f"Report: {out / 'report.md'}")
    print("Original 35 and targets preserved; timing review pending; no training performed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path,
                        default=WORK / "outputs/02_graduation_year_with_baseline")
    parser.add_argument("--frozen-run", type=Path,
                        default=MODEL / "outputs/checklist_retraining/20261120_frozen_main_tree")
    parser.add_argument("--raw-root", type=Path, default=Path(r"C:\Users\user\Downloads\EECE 490"))
    parser.add_argument("--out", type=Path, default=WORK / "outputs/06_graduation_need_comment_labels")
    args = parser.parse_args()
    run(args.source_dir.resolve(), args.frozen_run.resolve(), args.raw_root.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()

"""Audit trusted prepared cohorts without exporting individual student records."""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared", required=True, type=Path,
                        help="Trusted local website-updated directory containing prepared pickles")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Choose a new output path")
    paths = {name: args.prepared / f"{name}_updated.pkl" for name in ("training", "fall")}
    tables = {name: pd.read_pickle(path) for name, path in paths.items()}
    train, fall = tables["training"], tables["fall"]
    folds = []
    for index, (fit, valid) in enumerate(StratifiedGroupKFold(
        n_splits=5, shuffle=True, random_state=0,
    ).split(train, train.decision, groups=train.student), 1):
        overlap = set(train.student.iloc[fit]) & set(train.student.iloc[valid])
        if overlap:
            raise ValueError("Students overlap within a candidate validation fold")
        folds.append({"fold": index, "fit_requests": len(fit),
                      "validation_requests": len(valid), "student_overlap": len(overlap)})
    request_overlap = set(train.index.astype(str)) & set(fall.index.astype(str))
    if request_overlap or "202710" in set(train.term_code.astype(str)):
        raise ValueError("Fall requests entered the training cohort")
    if not train.index.is_unique or not fall.index.is_unique:
        raise ValueError("Duplicate request identities in a prepared cohort")
    report = {
        "cohorts": {
            name: {"requests": len(table), "students": table.student.nunique(),
                   "terms": sorted(table.term_code.astype(str).unique().tolist()),
                   "unique_request_ids": bool(table.index.is_unique),
                   "missing_student_ids": int(table.student.isna().sum())}
            for name, table in tables.items()
        },
        "request_overlap_between_training_and_fall": len(request_overlap),
        "student_overlap_between_training_and_fall": len(
            set(train.student.astype(str)) & set(fall.student.astype(str))),
        "candidate_grouped_validation": folds,
        "source_sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest()
                          for name, path in paths.items()},
        "limits": [
            "Audits supplied prepared tables; does not independently recover fitting provenance.",
            "Candidate folds reproduce the retraining recipe, not a new test of the deployed tree.",
            "Longitudinal students can recur across terms; identities are not prediction features.",
            "No new unseen-student generalization claim follows from temporal separation.",
            "Disjoint requests do not prove an untouched test or decision-time feature validity.",
            "Fall was held out from tree fitting and inspected for evaluation and allocation-policy "
            "diagnostics. The prepared tables cannot establish every historical selection decision.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

"""Reproduce the selected tree's development score, then fit all development requests."""

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import joblib
import pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text

REPO = Path(__file__).resolve().parents[2]
REVISION = "adc5fc69ea14fadeb7be0647ea416185298aade9"
TERMS = [202520, 202610, 202620]
EXPECTED_COUNTS = {202520: 182, 202610: 463, 202620: 285}
EXPECTED_MATRIX = [[459, 66, 8, 3], [137, 65, 5, 2], [47, 14, 92, 2], [11, 4, 1, 14]]
NEW_SECTION_THRESHOLD = 0.7


def archive_original_model(destination):
    archive = subprocess.check_output(
        ["git", "archive", REVISION, "model/capsis_model", "model/rules",
         "model/input_review/training_setup.json", "web/capsis_allocation", "pipeline/capsis_data"],
        cwd=REPO,
    )
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(destination, filter="data")


def source_hashes(args):
    files = {"cohort": args.cohort, "runner": Path(__file__)}
    for name, folder, entries in (
        ("clean", args.clean, ("requests", "decisions", "options", "sections", "meetings",
                              "enrollments", "overrides")),
        ("resis", args.resis, ("sections", "meetings", "course_sections_by_semester")),
        ("schedules", args.schedules, ("schedules_without_granted_sections",
                                      "meetings_without_granted_sections", "request_schedule_coverage")),
    ):
        files.update({f"{name}/{entry}.csv": folder / f"{entry}.csv" for entry in entries})
    return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}


def fit_model(trees, train, columns, depth):
    encoder = trees.Encoder().fit(train, columns)
    tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, random_state=0)
    tree.fit(encoder.transform(train), train.decision)
    return encoder, tree


def run(args, archived):
    # Load the exact feature preparation and grouped folds that reproduced 67.7%.
    sys.path[:0] = [str(archived / folder) for folder in ("model", "pipeline")]
    from capsis_model import trees
    from capsis_model.checklist_retraining import choose_depth

    before = source_hashes(args)
    setup = archived / "model/input_review/training_setup.json"
    columns = json.loads(setup.read_text(encoding="utf-8"))["input_columns"][:34]
    cohort = pd.read_csv(args.cohort, usecols=["request_id", "student", "term_code"]).set_index("request_id")
    if not cohort.index.is_unique or cohort.term_code.value_counts().to_dict() != EXPECTED_COUNTS:
        raise ValueError("Expected the original 930-request development cohort")
    frame, decisions = trees.load_frame(
        str(args.clean), str(args.resis), str(args.schedules), department=True, terms=TERMS
    )
    table = trees.request_table(frame, decisions, terms=TERMS).loc[cohort.index]
    if not table.student.astype(str).equals(cohort.student.astype(str)) or not table.term_code.equals(
        cohort.term_code
    ):
        raise ValueError("Development cohort identities differ")
    if len(set(columns)) != 34 or any(table[column].isna().all() for column in columns):
        raise ValueError("The original 34 inputs must be available")

    predictions = pd.Series(index=table.index, dtype="object")
    folds = []
    for i, (a, b) in enumerate(trees._groups_folds(table, 5, 0), 1):
        train, test = table.iloc[a], table.iloc[b]
        depth = choose_depth(train, columns, False)
        encoder, tree = fit_model(trees, train, columns, depth)
        predictions.loc[test.index] = trees.recommend(
            tree, encoder.transform(test), bar=NEW_SECTION_THRESHOLD
        )
        folds.append({"fold": i, "depth": depth, "test_requests": len(test)})
    matrix = pd.crosstab(table.decision, predictions).reindex(
        index=trees.ORDER, columns=trees.ORDER, fill_value=0
    )
    if predictions.isna().any() or matrix.to_numpy().tolist() != EXPECTED_MATRIX:
        raise ValueError("The preserved five-fold result was not reproduced")
    matched = int(table.decision.eq(predictions).sum())
    depth = choose_depth(table, columns, False)
    encoder, tree = fit_model(trees, table, columns, depth)
    fitted_predictions = trees.recommend(tree, encoder.transform(table), bar=NEW_SECTION_THRESHOLD)
    fitted_matches = int(table.decision.eq(fitted_predictions).sum())

    review = table.loc[table.decision.ne(predictions), ["term_code", "course", "decision", "label_flagged"]].copy()
    review["tree_prediction"] = predictions.loc[review.index]
    review["review_reason"] = "recorded_outcome"
    review.loc[(review.decision == "rejected") != (review.tree_prediction == "rejected"),
               "review_reason"] = "course_access"
    review.loc[(review.decision == "another section") & (review.tree_prediction == "requested section"),
               "review_reason"] = "section_preference_and_balance"
    review = review.sort_values(["review_reason", "term_code", "course"], kind="stable")
    review["review_verdict"] = ""
    review["source_reference"] = ""
    if before != source_hashes(args):
        raise ValueError("Source files changed during the run")

    args.out.mkdir(parents=True)
    joblib.dump({"encoder": encoder, "tree": tree, "input_columns": columns,
                 "new_section_threshold": NEW_SECTION_THRESHOLD, "source_revision": REVISION},
                args.out / "tree.joblib")
    (args.out / "tree_rules.txt").write_text(
        export_text(tree, feature_names=list(encoder.transform(table).columns)), encoding="utf-8"
    )
    review.to_csv(args.out / "private_development_review.csv", index_label="request_id")
    result = {
        "source_revision": REVISION,
        "source_sha256": before,
        "inputs": columns,
        "development_requests": EXPECTED_COUNTS,
        "five_fold": {"matches": matched, "total": len(table), "accuracy": matched / len(table),
                      "decision_order": trees.ORDER, "confusion_matrix": EXPECTED_MATRIX, "folds": folds},
        "fitted_tree": {"depth": depth, "min_samples_leaf": 5, "new_section_threshold": NEW_SECTION_THRESHOLD,
                        "training_matches": fitted_matches, "training_accuracy": fitted_matches / len(table)},
        "review": {"total": len(review), "by_reason": review.review_reason.value_counts().to_dict(),
                   "flagged_source_labels": int(review.label_flagged.sum())},
        "tested_final_semester": False,
    }
    (args.out / "development_results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"Reproduced {matched}/{len(table)}; fitted depth {depth} on all {len(table)} requests.")
    print(f"Private review: {len(review)} cases. Results: {args.out / 'development_results.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("clean", "resis", "schedules", "cohort", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output directory")
    with tempfile.TemporaryDirectory(prefix="capsis-tree-source-") as temp:
        archived = Path(temp)
        archive_original_model(archived)
        run(args, archived)


if __name__ == "__main__":
    main()

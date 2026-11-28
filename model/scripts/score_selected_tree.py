"""Score a private saved tree on Fall 2026–2027 without fitting it again."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import joblib
import pandas as pd
from fit_selected_tree import EXPECTED_COUNTS, REVISION, archive_original_model, source_hashes
from sklearn.metrics import confusion_matrix

TEST_TERM = 202710


def score_rows(rows, decisions):
    grid = confusion_matrix(rows["department"], rows["tree"], labels=decisions)
    size = int(grid.sum())
    exact = int(grid.trace())
    return {
        "requests": size,
        "exact_matches": exact,
        "exact_accuracy": exact / size if size else None,
        "requested_section_baseline_matches": int(grid[0, :].sum()),
        "course_access_agreement": int(grid[:-1, :-1].sum() + grid[-1, -1]),
        "granted_predicted_rejected": int(grid[:-1, -1].sum()),
        "rejected_predicted_granted": int(grid[-1, :-1].sum()),
        "confusion_matrix": grid.tolist(),
    }


def staff_advisory(rows):
    """Keep denial predictions visible for review without presenting them as decisions."""
    advice = rows[["course", "year", "tree"]].copy()
    advice["advisory"] = advice.tree.replace({"rejected": "human_intervention"})
    return advice


def score(args, archived):
    sys.path[:0] = [str(archived / folder) for folder in ("model", "pipeline")]
    from capsis_model import trees

    receipt = json.loads((args.fit_dir / "development_results.json").read_text(encoding="utf-8"))
    before = source_hashes(args)
    expected = {name: digest for name, digest in receipt["source_sha256"].items() if name != "runner"}
    if {name: digest for name, digest in before.items() if name != "runner"} != expected:
        raise ValueError("The source inputs differ from the saved training run")
    cohort = pd.read_csv(args.cohort, usecols=["request_id", "student", "term_code"]).set_index("request_id")
    if not cohort.index.is_unique or cohort.term_code.value_counts().to_dict() != EXPECTED_COUNTS:
        raise ValueError("Expected the original development membership")
    model_path = args.fit_dir / "tree.joblib"
    digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
    # Load only the trusted artifact generated locally by fit_selected_tree.py.
    saved = joblib.load(model_path)
    if (
        saved["source_revision"] != REVISION
        or saved["input_columns"] != receipt["inputs"]
        or saved["tree"].tree_.n_node_samples[0] != len(cohort)
        or saved["tree"].max_depth != receipt["fitted_tree"]["depth"]
        or saved["new_section_threshold"] != receipt["fitted_tree"]["new_section_threshold"]
    ):
        raise ValueError("Saved tree does not match its development receipt")
    frame, decisions = trees.load_frame(
        str(args.clean), str(args.resis), str(args.schedules), department=True, terms=[TEST_TERM]
    )
    table = trees.request_table(frame, decisions, terms=[TEST_TERM])
    if table.empty or not table.index.is_unique or table.index.isin(cohort.index).any():
        raise ValueError("The test requests must be distinct from the training requests")
    recorded = pd.read_csv(args.clean / "requests.csv", usecols=["request_id", "term_code"])
    test_roster = recorded.loc[recorded.term_code.eq(TEST_TERM), "request_id"]
    if set(table.term_code) != {TEST_TERM} or not table.index.isin(test_roster).all():
        raise ValueError("Unexpected term or request in the evaluation")
    test_rows = pd.DataFrame(
        {"department": table.decision, "year": table.class_level, "course": table.course,
         "seen_student": table.student.astype(str).isin(cohort.student.astype(str)),
         "tree": trees.recommend(saved["tree"], saved["encoder"].transform(table),
                                 bar=saved["new_section_threshold"])},
        index=table.index,
    )
    unseen = ~test_rows["seen_student"]
    result = {
        "scope": "Retrospective semester test of the frozen 34-input tree; this term was previously inspected.",
        "source_revision": REVISION,
        "frozen_tree_sha256": digest,
        "training_requests": len(cohort),
        "training_terms": EXPECTED_COUNTS,
        "test_term": TEST_TERM,
        "recorded_requests": len(test_roster),
        "unscored_requests": len(test_roster) - len(test_rows),
        "decision_order": trees.ORDER,
        "all": score_rows(test_rows, trees.ORDER),
        "unseen_students": score_rows(test_rows.loc[unseen], trees.ORDER),
        "returning_students": score_rows(test_rows.loc[~unseen], trees.ORDER),
    }
    if before != source_hashes(args) or hashlib.sha256(model_path.read_bytes()).hexdigest() != digest:
        raise ValueError("An input or the saved tree changed during evaluation")
    args.out.mkdir(parents=True)
    test_rows.to_csv(args.out / "private_predictions.csv", index_label="request_id")
    staff_advisory(test_rows).to_csv(args.out / "private_staff_advisory.csv", index_label="request_id")
    (args.out / "semester_results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(result), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("clean", "resis", "schedules", "cohort", "fit-dir", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output directory")
    with tempfile.TemporaryDirectory(prefix="capsis-evaluation-source-") as folder:
        archived = Path(folder)
        archive_original_model(archived)
        score(args, archived)


if __name__ == "__main__":
    main()

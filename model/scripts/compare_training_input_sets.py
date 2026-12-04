"""Compare input sets using only earlier-term training data and grouped validation."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.tree import DecisionTreeClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capsis_model.capacity_rule import INPUTS  # noqa: E402
from capsis_model.predictor_encoder import Encoder, recommend  # noqa: E402


def fit_and_predict(training, validation, columns):
    encoder = Encoder().fit(training, columns)
    encoded = encoder.transform(training[columns])
    keep = [key for key in encoded if encoded[key].dropna().nunique() >= 2]
    model = DecisionTreeClassifier(max_depth=5, min_samples_leaf=5, random_state=0)
    model.fit(encoded[keep].to_numpy(float), training.decision.to_numpy())
    return recommend(model, encoder.transform(validation[columns])[keep].to_numpy(float))


def leave_one_term_out(train, fields):
    results = {}
    for term in sorted(train.term_code.unique()):
        fit = train[train.term_code != term]
        held = train[train.term_code == term]
        arms = {}
        for name, columns in (("three", list(INPUTS)), ("ten", fields)):
            predictions = fit_and_predict(fit, held, columns)
            arms[name] = {
                "matches": int(np.sum(predictions == held.decision.to_numpy())),
                "balanced_accuracy": float(balanced_accuracy_score(held.decision, predictions)),
            }
        results[str(term)] = {
            "requests": len(held), "training_requests": len(fit), "results": arms,
        }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True, help="Trusted local baseline packet")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    training_path = args.baseline / "updated/training_updated.pkl"
    competition_path = args.baseline / "competition/training-competition-features.csv"
    train = pd.read_pickle(training_path)
    competition = pd.read_csv(competition_path, index_col="request_id")
    train = train.join(competition)
    if set(train.term_code.astype(str)) != {"202520", "202610", "202620"} or len(train) != 930:
        raise ValueError("Expected the three earlier fitting terms and 930 requests")
    root = Path(__file__).resolve().parents[2]
    fields = json.loads((root / "web/workflow/model_artifacts/pr70_tree.json").read_bytes())[
        "input_columns"
    ]
    truth = train.decision.to_numpy()
    folds = list(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=0).split(
        train, truth, groups=train.student,
    ))
    results, correct = {}, {}
    for name, columns in (("three", list(INPUTS)), ("ten", fields)):
        predictions = np.empty(len(train), dtype=object)
        for fit, held in folds:
            assert set(train.student.iloc[fit]).isdisjoint(train.student.iloc[held])
            predictions[held] = fit_and_predict(train.iloc[fit], train.iloc[held], columns)
        correct[name] = predictions == truth
        results[name] = {
            "inputs": columns,
            "matches": int(np.sum(predictions == truth)),
            "balanced_accuracy": float(balanced_accuracy_score(truth, predictions)),
            "fold_matches": [int(np.sum(predictions[held] == truth[held])) for _, held in folds],
        }
    paired = pd.DataFrame({
        "difference": correct["three"].astype(int) - correct["ten"].astype(int),
        "requests": 1,
    }).groupby(train.student.to_numpy()).sum().to_numpy()
    rng = np.random.default_rng(0)
    sample = paired[rng.integers(len(paired), size=(2000, len(paired)))].sum(axis=1)
    interval = np.quantile(100 * sample[:, 0] / sample[:, 1], [0.025, 0.975])
    report = {
        "scope": "Matched training-only development comparison; no Fall rows or outcomes read.",
        "requests": len(train),
        "students": int(train.student.nunique()),
        "fold_sizes": [len(held) for _, held in folds],
        "recipe": "Five grouped stratified folds; fold-local encoder; depth 5, leaf 5, seed 0.",
        "sklearn_version": sklearn.__version__,
        "source_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in (training_path, competition_path)
        },
        "results": results,
        "three_minus_ten_agreement_pp": 100 * paired[:, 0].sum().item() / len(train),
        "paired_student_bootstrap_95_percent_pp": interval.tolist(),
        "leave_one_earlier_term_out": leave_one_term_out(train, fields),
        "limit": "Category agreement only; does not select a deployed allocator or prove access.",
    }
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

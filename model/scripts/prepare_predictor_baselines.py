"""Prepare private Fall baseline predictions; never replace the deployed tree.

Use the native selected-release environment and authorized prepared historical
inputs. The selected tree is scored from its frozen JSON, not fitted here.
Alternative recipes are fixed before this comparison; Fall is evaluation only.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from retrain_shared_capacity import score
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--encoder-source", type=Path,
                        help="Optional upstream encoder directory; defaults to the bundled encoder")
    parser.add_argument("--paired-inputs", required=True, type=Path)
    parser.add_argument("--artifact", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--include-sensitivity", action="store_true")
    parser.add_argument("--include-capacity-control", action="store_true",
                        help="Include historical capacity rule and three-input diagnostic")
    parser.add_argument("--include-retrospective-controls", action="store_true",
                        help="Include the superseded three-feature rule; never a primary baseline")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Choose a new private output path")
    if sklearn.__version__ != "1.9.1":
        raise ValueError("Use the selected-release scikit-learn 1.9.1 environment")
    if args.encoder_source:
        sys.path.insert(0, str(args.encoder_source.resolve()))
        from decision_tree_model import Encoder, recommend
        encoder_path = args.encoder_source / "decision_tree_model.py"
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from capsis_model.predictor_encoder import Encoder, recommend
        encoder_path = Path(__file__).resolve().parents[1] / "capsis_model/predictor_encoder.py"

    train_path = args.run / "updated/training_updated.pkl"
    fall_path = args.run / "updated/fall_updated.pkl"
    comp_path = args.run / "competition/training-competition-features.csv"
    train = pd.read_pickle(train_path)
    fall = pd.read_pickle(fall_path)
    competition = pd.read_csv(comp_path, index_col="request_id")
    train = train.join(competition)
    artifact = json.loads(args.artifact.read_bytes())
    paired = json.loads(args.paired_inputs.read_bytes())
    references = list(paired["requests"])
    if set(references) != set(fall.index) or len(train) != 930 or len(fall) != 188:
        raise ValueError("Expected the verified 930-training / 188-Fall cohort")
    if set(train.index) & set(references):
        raise ValueError("Training and Fall request identities overlap")
    fields = artifact["input_columns"]
    inputs = pd.DataFrame.from_dict(
        {ref: paired["requests"][ref]["features"] for ref in references}, orient="index")
    truth = fall.loc[references, "decision"]
    if list(inputs.columns) != fields:
        inputs = inputs[fields]
    frozen = [score(artifact, inputs.loc[ref]) for ref in references]
    recipes = {}
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from capsis_model.capacity_rule import INPUTS as CAPACITY_INPUTS
    from capsis_model.capacity_rule import capacity_rule

    def fit_predict(name, columns, model, threshold=False):
        encoder = Encoder().fit(train, columns)
        xt = encoder.transform(train[columns])
        keep = [c for c in xt if xt[c].dropna().nunique() >= 2]
        xf = encoder.transform(inputs[columns] if set(columns) <= set(fields)
                               else fall.loc[references, columns])
        model.fit(xt[keep].to_numpy(float), train.decision.to_numpy(object))
        pred = (recommend(model, xf[keep].to_numpy(float)) if threshold else
                model.predict(xf[keep].to_numpy(float)))
        recipes[name] = {"inputs": columns, "parameters": model.get_params(),
                         "new_section_probability_threshold": .7 if threshold else None}
        return list(pred)

    predictions = {"Decision tree + allocator (ours)": frozen}
    predictions["Random forest + allocator"] = fit_predict(
        "Random forest + allocator", fields,
        RandomForestClassifier(n_estimators=400, max_depth=8, min_samples_leaf=3,
                               random_state=0, n_jobs=1))
    predictions["Gradient boosting + allocator"] = fit_predict(
        "Gradient boosting + allocator", fields,
        HistGradientBoostingClassifier(random_state=0, early_stopping=False,
            l2_regularization=1., learning_rate=.03, max_iter=300, max_leaf_nodes=7,
            min_samples_leaf=5))
    base = ["major", "class_level", "submit_rank", "course_level", "sections_of_course",
            "n_clash_free_options", "course_total_requests_per_seat", "asked_fill_rank",
            "asked_room_seats_left_at_open", "asked_section_registered_requesters",
            "course_unmet_room"]
    predictions["Previous base-input tree + allocator"] = fit_predict(
        "Previous base-input tree + allocator", base,
        DecisionTreeClassifier(max_depth=5, min_samples_leaf=5, random_state=0), True)
    modal = train.groupby("course").decision.agg(lambda s: s.value_counts().idxmax())
    predictions["Per-course majority + allocator"] = list(
        fall.loc[references, "course"].map(modal).fillna("requested section"))
    predictions["Always requested + allocator"] = ["requested section"] * len(references)
    if args.include_retrospective_controls or args.include_capacity_control:
        predictions["Capacity rule + allocator"] = [
            capacity_rule(inputs.loc[ref]) for ref in references]
        recipes["Capacity rule + allocator"] = {
            "inputs": list(CAPACITY_INPUTS), "fitted_parameters": False,
            "status": "Superseded retrospective diagnostic; not the primary non-ML baseline",
            "rule": "Requested if opening room is positive or unknown; otherwise another "
                    "if a clash-free alternative exists; otherwise new-section review "
                    "if unmet room demand is positive/unknown, else rejection review.",
            "boundaries": "Natural zero and positive-count tests; not tuned on Fall",
            "unknown_occupancy": "Retain preference; downstream evidence checks still apply",
            "provenance": "Independent implementation; unavailable ea7482e was not applied",
        }
    if args.include_capacity_control:
        name = "Three-input learned tree control + allocator"
        predictions[name] = fit_predict(name, list(CAPACITY_INPUTS),
            DecisionTreeClassifier(max_depth=5, min_samples_leaf=5, random_state=0), True)
    if args.include_sensitivity:
        for depth, leaf in ((4, 3), (None, 1)):
            name = f"Forest sensitivity depth={depth} leaf={leaf} + allocator"
            predictions[name] = fit_predict(name, fields, RandomForestClassifier(
                n_estimators=400, max_depth=depth, min_samples_leaf=leaf,
                random_state=0, n_jobs=1))
        for leaves, rate in ((15, .03), (7, .1)):
            name = f"Boosting sensitivity leaves={leaves} rate={rate} + allocator"
            predictions[name] = fit_predict(name, fields, HistGradientBoostingClassifier(
                random_state=0, early_stopping=False, l2_regularization=1.,
                learning_rate=rate, max_iter=300, max_leaf_nodes=leaves, min_samples_leaf=5))
    classes = sorted(train.decision.unique())
    frequencies = train.decision.value_counts(normalize=True)
    for seed in range(20):
        predictions[f"Training-frequency random + allocator / seed {seed}"] = list(
            np.random.default_rng(seed).choice(classes, size=len(references),
                p=[frequencies[c] for c in classes]))
    output = {"scope": "Private predictions for matched downstream allocation comparison",
              "sklearn_version": sklearn.__version__, "training_requests": len(train),
              "fall_requests": len(references), "frozen_tree_not_refitted": True,
              "selected_inputs": fields, "recipes": recipes,
              "cohort": references, "truth": list(truth), "predictions": predictions,
              "category_correct": {name: int(np.sum(np.asarray(pred) == truth.to_numpy()))
                                   for name, pred in predictions.items()},
              "source_sha256": {str(p): digest(p) for p in (
                  train_path, fall_path, comp_path, args.artifact, args.paired_inputs,
                  encoder_path, Path(__file__).resolve().parents[1] /
                  "capsis_model/capacity_rule.py")},
              "limits": ["Retrospective comparison; Fall previously inspected.",
                  "Alternative recipes reused, not retuned on this Fall comparison.",
                  "RF/boosting use the current ten inputs; older screenshot used a different input menu.",
                  "Previous base-input tree uses eleven base fields, so is not a matched-input ablation.",
                  "Twenty seeded random runs describe variation, not prospective confidence intervals."]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"category_correct": output["category_correct"],
                      "frozen_tree_not_refitted": True}, indent=2))


if __name__ == "__main__":
    main()

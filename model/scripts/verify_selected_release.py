"""Compare a trusted local selected-model refit with the frozen website JSON tree."""

import argparse
import hashlib
import importlib
import json
import sys
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from retrain_shared_capacity import score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path,
                        help="Approved local fitted artifact directory, not uploaded pickle files")
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--artifact", type=Path, default=Path(__file__).resolve().parents[2] /
                        "web/workflow/model_artifacts/pr70_tree.json")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--require-match", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Choose a new output path")
    metadata = json.loads((args.models / "training_metadata.json").read_bytes())
    if metadata["sklearn_version"] != sklearn.__version__:
        raise ValueError("Use the fitted artifact's native scikit-learn version")
    sys.path.insert(0, str(args.source.resolve() / "last-and-final-system"))
    native = importlib.import_module("decision_tree_model")
    fitted = joblib.load(args.models / metadata["models"]["selected"]["model_file"])
    frame = pd.read_csv(args.inputs, index_col="request_id")
    artifact = json.loads(args.artifact.read_bytes())
    if not frame.index.is_unique or fitted["inputs"] != artifact["input_columns"]:
        raise ValueError("The input identities or selected input contract do not match")
    predictions = native.recommend(fitted["tree"], fitted["encoder"].transform(
        frame[fitted["inputs"]]), fitted["new_section_threshold"])
    frozen = np.array([score(artifact, row) for _, row in frame.iterrows()])
    matches = int(np.sum(predictions == frozen))
    report = {
        "sklearn_version": sklearn.__version__, "requests": len(frame),
        "matching_frozen_predictions": matches, "all_predictions_match": matches == len(frame),
        "native_prediction_counts": dict(Counter(predictions)),
        "frozen_prediction_counts": dict(Counter(frozen)),
        "input_sha256": hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
        "normalized_json_sha256": hashlib.sha256(
            args.artifact.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "scope": "Prediction parity on supplied rows; not proof of an untouched evaluation.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if args.require_match and matches != len(frame):
        raise ValueError("The refit does not reproduce every frozen website prediction")


if __name__ == "__main__":
    main()

"""Verify an extracted original34 freeze; optionally load its trusted saved tree."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def verify(root, smoke=False):
    root = root.resolve()
    manifest = json.loads((root / "FREEZE_MANIFEST.json").read_text(encoding="utf-8"))
    expected = manifest["files"]
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if actual != set(expected) | {"FREEZE_MANIFEST.json"}:
        raise ValueError("Archive contains missing or unexpected files")
    for name, record in expected.items():
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Unsafe archive path")
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("Archive content changed: " + name)
    result = {"all_file_hashes_verified": True, "files": len(expected), "model_loaded": False}
    if smoke:
        # Load only this locally created, hash-verified trusted archive's pickle files.
        sys.path.insert(0, str(root / "project/model"))
        import joblib
        import numpy as np

        schema = json.loads((root / "input_data/schema.json").read_text())
        frame = joblib.load(root / "input_data/reference34.joblib")
        saved = joblib.load(root / "models/full34/development_tree.joblib")
        if saved["encoder"].columns != schema["input_columns"]:
            raise ValueError("Saved encoder differs from the frozen 34 inputs")
        probabilities = saved["tree"].predict_proba(saved["encoder"].transform(frame.iloc[:8]))
        if not np.isfinite(probabilities).all() or not np.allclose(probabilities.sum(axis=1), 1):
            raise ValueError("Archived tree probability smoke check failed")
        result.update(model_loaded=True, smoke_rows=8, inputs=34,
                      source_module=str(sys.modules["capsis_model.trees"].__file__),
                      no_training_performed=True, no_holdout_scored=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    print(json.dumps(verify(args.root, args.smoke), indent=2))

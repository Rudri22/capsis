"""Load an approved locally retrained tree and predict decision categories."""
import sys
import json
from pathlib import Path

import joblib
import pandas as pd

root = Path(__file__).resolve().parent.parent
model_root = root / "work" / "fall_private" / "pinned" / "model"
if str(model_root) not in sys.path:
    sys.path.insert(0, str(model_root))
from capsis_model.trees import recommend


def predict(features, artifact_path=None):
    if not isinstance(features, pd.DataFrame) or not features.index.is_unique:
        raise ValueError("Features need a unique request index")
    path = Path(artifact_path) if artifact_path else root / "work/fall_private/last_final/tree_11_inputs_final.joblib"
    fitted = joblib.load(path)
    columns = fitted["inputs"]
    release = json.loads((root / "work/capsis_allocator/model/released/selected_tree.json").read_text())
    all_columns = release["input_columns"]
    used = {n["feature"].split("=", 1)[0] for n in release["nodes"] if "feature" in n}
    allowed_11 = [column for column in all_columns if column in used]
    if columns not in (all_columns, allowed_11) or set(features.columns) != set(columns):
        raise ValueError("Provide exactly the approved 11 or 34 tree inputs")
    if len(features.columns) != len(columns):
        raise ValueError("Duplicate tree inputs are not allowed")
    encoded = fitted["encoder"].transform(features[columns])
    decisions = recommend(fitted["tree"], encoded, bar=fitted["new_section_threshold"])
    return pd.Series(decisions, index=features.index, name="tree_decision")

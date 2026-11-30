"""Load an approved locally retrained tree and predict decision categories."""
import json
from pathlib import Path

import joblib
import pandas as pd

root = Path(__file__).resolve().parent.parent
from decision_tree_model import recommend
from model_selection import DEFAULT_MODELS, SELECTED_INPUTS, validate_selected


def predict(features, artifact_path=None):
    if not isinstance(features, pd.DataFrame) or not features.index.is_unique:
        raise ValueError("Features need a unique request index")
    path = Path(artifact_path) if artifact_path else DEFAULT_MODELS / "tree_selected_inputs_final.joblib"
    fitted = joblib.load(path)
    if artifact_path is None:
        metadata = json.loads((DEFAULT_MODELS / 'training_metadata.json').read_text(encoding='utf-8'))
        validate_selected(fitted, metadata, model_path=path)
    columns = fitted["inputs"]
    release_path = root / 'model/released/selected_tree.json'
    release = json.loads(release_path.read_text(encoding='utf-8'))
    all_columns = release["input_columns"]
    used = {n["feature"].split("=", 1)[0] for n in release["nodes"] if "feature" in n}
    allowed_11 = [column for column in all_columns if column in used]
    if columns not in (all_columns, allowed_11, SELECTED_INPUTS) or set(features.columns) != set(columns):
        raise ValueError("Provide exactly the approved 11, 34, or the selected tree inputs")
    if len(features.columns) != len(columns):
        raise ValueError("Duplicate tree inputs are not allowed")
    encoded = fitted["encoder"].transform(features[columns])
    decisions = recommend(fitted["tree"], encoded, threshold=fitted["new_section_threshold"])
    return pd.Series(decisions, index=features.index, name="tree_decision")


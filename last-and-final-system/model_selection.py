"""The selected model contract, independent of experimental analysis.

The selected model is the 18-input system: the 11 approved base inputs plus the
seven competition inputs (competition_inputs.py). The base inputs remain the
11 fields the released updated tree used; the seven competition inputs encode
the department's capacity and priority rules.
"""
import hashlib
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parent
PROFILE = PROJECT / 'selected_model.json'
DEFAULT_MODELS = ROOT / 'local-output/selected-system/models'

BASE_INPUTS = [
    'major', 'class_level', 'submit_rank', 'course_level', 'sections_of_course',
    'n_clash_free_options', 'course_total_requests_per_seat', 'asked_fill_rank',
    'asked_room_seats_left_at_open', 'asked_section_registered_requesters', 'course_unmet_room',
]
COMPETITION_INPUTS = [
    'estimated_openings', 'joker', 'requested_crn_requests', 'higher_priority_competitors',
    'unresolved_priority_competitors', 'other_course_jokers', 'clash_free_alternatives',
]
SELECTED_INPUTS = BASE_INPUTS + COMPETITION_INPUTS


def selection():
    profile = json.loads(PROFILE.read_text(encoding='utf-8'))
    release = json.loads((ROOT / 'model/released/selected_tree.json').read_text(encoding='utf-8'))
    used = {n['feature'].split('=', 1)[0] for n in release['nodes'] if 'feature' in n}
    approved_base = [c for c in release['input_columns'] if c in used]
    if approved_base != BASE_INPUTS or len(approved_base) != 11:
        raise ValueError('Selected base inputs must match the approved 11-field released tree')
    if profile['schema'] != '18' or profile['feature_version'] != 'updated' or profile['inputs'] != SELECTED_INPUTS or len(SELECTED_INPUTS) != 18:
        raise ValueError('Selected model must use the approved 18-input contract (11 base + 7 competition)')
    return profile


def validate_selected(fitted, metadata, *, require_frozen=False, model_path=None):
    profile = selection()
    if fitted['inputs'] != profile['inputs'] or metadata.get('feature_version') != profile['feature_version']:
        raise ValueError('Selected model requires the approved 18 inputs and updated preparation')
    if metadata.get('training_requests') != 930 or metadata.get('training_students') != 470:
        raise ValueError('Selected training cohort changed')
    if profile.get('course_groups_sha256') and metadata.get('course_groups_sha256') != profile['course_groups_sha256']:
        raise ValueError('Selected model requires the confirmed shared-course preparation')
    params = fitted['tree'].get_params()
    for key, expected in profile['recipe'].items():
        actual = fitted['new_section_threshold'] if key == 'new_section_threshold' else params[key]
        if actual != expected:
            raise ValueError('Model differs from the selected baseline recipe: ' + key)
    if require_frozen and (model_path is None or hashlib.sha256(Path(model_path).read_bytes()).hexdigest() != profile.get('baseline_model_sha256')):
        raise ValueError('Selected replay requires the frozen baseline artifact; evaluate refinements separately')
    return profile


def input_quality(features):
    """Aggregate missingness only; absent columns are errors, missing values stay missing."""
    import pandas as pd
    from decision_tree_model import Encoder, UNKNOWN
    profile = selection()
    if not features.index.is_unique or features.columns.duplicated().any() or set(features.columns) != set(profile['inputs']):
        raise ValueError('Selected prediction needs exactly the 18 selected inputs and unique request rows')
    missing = {}
    for column in profile['inputs']:
        values = features[column]
        absent = Encoder._text(values).eq(UNKNOWN) if column == 'major' else pd.to_numeric(values, errors='coerce').isna()
        missing[column] = int(absent.sum())
    return dict(requests=len(features), inputs=len(profile['inputs']), missing_by_input=missing,
                note='Missing values remain unknown; this report does not establish completeness or eligibility. A section rank is intentionally blank when there is only one section to compare.')

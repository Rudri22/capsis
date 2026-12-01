"""Train the selected 10-input model inside the system.

Fits the 7 base plus 3 competition inputs (the inputs the tree uses) on the approved
930 training requests, using the selected recipe (depth 5, min leaf 5, no class
weighting, seed 0, 0.70 new-section threshold). Writes the model artifact and a
training_metadata.json compatible with run_prepared_fall. No Fall data is used.
"""
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.tree import DecisionTreeClassifier

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parent
import sys
sys.path[:0] = [str(PROJECT), str(ROOT / 'model')]

from decision_tree_model import Encoder
from model_selection import selection, validate_selected, COMPETITION_INPUTS
from validate_updated_inputs import load_updated

TRAINING = ROOT / 'last_final_data' / '34 input clean data.csv'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fit(table, inputs, recipe):
    encoder = Encoder().fit(table, inputs)
    tree = DecisionTreeClassifier(max_depth=recipe['max_depth'], min_samples_leaf=recipe['min_samples_leaf'],
                                  class_weight=recipe['class_weight'], random_state=recipe['random_state'])
    tree.fit(encoder.transform(table[inputs]), table.decision)
    return dict(encoder=encoder, tree=tree, inputs=list(inputs),
                new_section_threshold=recipe['new_section_threshold'], role='selected_18_input')


def run(*, updated_inputs, competition, output):
    updated_inputs, competition, output = (Path(p).resolve() for p in (updated_inputs, competition, output))
    profile = selection()
    raw = TRAINING.read_bytes()
    training_sha = hashlib.sha256(raw).hexdigest()
    original = pd.read_csv(TRAINING, dtype={'request_id': str, 'student': str}).set_index('request_id')
    base = load_updated(updated_inputs, 'training', original, ROOT)
    comp_manifest = json.loads((competition / 'manifest.json').read_text())
    if comp_manifest['updated_manifest_sha256'] != digest(updated_inputs / 'manifest.json'):
        raise ValueError('Competition inputs were built from a different updated-input preparation')
    extra = pd.read_csv(competition / 'training-competition-features.csv', dtype={'request_id': str}).set_index('request_id')
    if list(extra.columns) != COMPETITION_INPUTS or not base.index.equals(extra.index):
        raise ValueError('Competition features do not match the selected contract or cohort')
    table = pd.concat([base.drop(columns=COMPETITION_INPUTS, errors='ignore'), extra], axis=1)
    inputs = profile['inputs']
    if len(table) != 930 or table.student.nunique() != 470 or len(inputs) != 10:
        raise ValueError('Selected 10-input training cohort or contract changed')
    model = fit(table, inputs, profile['recipe'])
    metadata = dict(feature_version='updated', training_requests=930, training_students=470,
                    course_groups_sha256=profile.get('course_groups_sha256'))
    validate_selected(model, metadata)
    output.mkdir(parents=True, exist_ok=False)
    artifact = output / 'tree_selected_inputs_final.joblib'
    joblib.dump(model, artifact)
    report = dict(training_requests=930, training_students=470, training_sha256=training_sha,
                  sklearn_version=sklearn.__version__, feature_version='updated',
                  updated_manifest_sha256=digest(updated_inputs / 'manifest.json'),
                  course_groups_sha256=profile.get('course_groups_sha256'),
                  competition_manifest_sha256=digest(competition / 'manifest.json'),
                  competition_fall_sha256=comp_manifest['outputs']['fall'],
                  baseline_type='selected 11-input decision tree',
                  models={'selected': dict(inputs=10, model_file=artifact.name,
                                           model_sha256=digest(artifact))})
    (output / 'training_metadata.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('training_requests', 'feature_version', 'models')}, indent=2))
    return artifact


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--updated-inputs', type=Path, required=True)
    p.add_argument('--competition', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True, help='New models directory')
    a = p.parse_args()
    run(updated_inputs=a.updated_inputs, competition=a.competition, output=a.output)


if __name__ == '__main__':
    main()

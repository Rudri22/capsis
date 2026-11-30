"""Train approved trees from the organized 930-request training file only.

Example: python last-and-final-system/train_from_organized.py --output local-output/models
No test labels or Fall inputs are used for training or depth selection.
Use --selected with --updated-inputs for only the selected 11-input baseline.
"""
import argparse
import hashlib
import json
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.tree import DecisionTreeClassifier

from decision_tree_model import Encoder, NEW_SECTION_BAR, recommend

ROOT = Path(__file__).resolve().parent.parent
TRAINING = ROOT / 'last_final_data' / '34 input clean data.csv'
RELEASE = ROOT / 'model' / 'released' / 'selected_tree.json'
EXPECTED_SHA256 = '39bcf4fb14f4d706837b7ae9c2d948033f5ccfc23e2c86c64939e0175255eabe'


def grouped_folds(table):
    groups = table.student.astype(str).str.strip()
    if table.empty or not table.index.is_unique or table.student.isna().any() or groups.eq('').any():
        raise ValueError('Training requires unique requests and known student groups')
    n = min(5, groups.nunique())
    if n < 2:
        raise ValueError('Grouped validation needs at least two students')
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore', message='The least populated class')
        try:
            folds = list(StratifiedGroupKFold(n_splits=n, shuffle=True, random_state=0).split(
                table, table.decision, groups=groups))
        except ValueError:
            folds = []
        if not folds or any(not len(a) or not len(b) for a, b in folds):
            folds = list(GroupKFold(n_splits=n).split(table, groups=groups))
    for a, b in folds:
        if set(groups.iloc[a]) & set(groups.iloc[b]):
            raise ValueError('Student appears on both sides of a validation fold')
    return folds


def train_one(table, columns, folds, fixed_depth=None):
    scores = {}
    for depth in (2, 3, 4, 5):
        correct = total = 0
        for train_idx, valid_idx in folds:
            train, valid = table.iloc[train_idx], table.iloc[valid_idx]
            encoder = Encoder().fit(train, columns)
            tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, random_state=0)
            tree.fit(encoder.transform(train), train.decision)
            predicted = recommend(tree, encoder.transform(valid))
            correct += int((predicted == valid.decision.to_numpy(dtype=object)).sum())
            total += len(valid)
        scores[depth] = correct / total
    best = max(scores.values())
    chosen_depth = fixed_depth if fixed_depth is not None else min(depth for depth, score in scores.items() if score >= best - 1e-9)
    encoder = Encoder().fit(table, columns)
    tree = DecisionTreeClassifier(max_depth=chosen_depth, min_samples_leaf=5, random_state=0)
    tree.fit(encoder.transform(table), table.decision)
    return {'encoder': encoder, 'tree': tree, 'inputs': list(columns),
            'new_section_threshold': NEW_SECTION_BAR}, chosen_depth, scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True,
                        help='New directory for locally generated models and aggregate metadata')
    parser.add_argument('--training', type=Path, default=TRAINING)
    parser.add_argument('--release', type=Path, default=RELEASE)
    parser.add_argument('--updated-inputs', type=Path,
                        help='Verified prepare_updated_inputs output; same approved cohort and labels')
    parser.add_argument('--schema', choices=('both', '11', '34'), default='both',
                        help='Train only the requested schema; both retains historical comparison behavior')
    parser.add_argument('--selected', action='store_true',
                        help='Train only the selected updated 11-input baseline and verify its recipe')
    args = parser.parse_args()
    if args.selected and (not args.updated_inputs or args.schema == '34'):
        parser.error('--selected requires --updated-inputs and the 11-input schema')
    schemas = ('11',) if args.selected else ('34', '11') if args.schema == 'both' else (args.schema,)
    raw = args.training.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    # Git on Windows can expand LF to CRLF without changing any CSV values.
    if hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest() != EXPECTED_SHA256:
        raise ValueError('Training file differs from the user-approved 34-input dataset')
    release = json.loads(args.release.read_text(encoding='utf-8'))
    full = release['input_columns']
    used = {node['feature'].split('=', 1)[0] for node in release['nodes'] if 'feature' in node}
    small = [col for col in full if col in used]
    if len(full) != 34 or len(small) != 11 or 'term_code' in full or 'term_type' in full:
        raise ValueError('Selected-tree input schema is not the approved 34/11 schema')
    table = pd.read_csv(args.training, dtype={'request_id': str, 'student': str}).set_index('request_id')
    if (len(table) != 930 or table.student.nunique() != 470 or
            set(table.term_code.astype(str)) != {'202520', '202610', '202620'} or
            not table.index.is_unique or not set(full).issubset(table.columns)):
        raise ValueError('Training cohort or columns do not match the approved dataset')
    if set(table.decision.dropna()) - {'requested section', 'another section', 'new section', 'rejected'} or table.decision.isna().any():
        raise ValueError('Unexpected or missing training decision')
    feature_version = 'original'
    updated_manifest_sha256 = None
    course_groups_sha256 = None
    if args.updated_inputs:
        from validate_updated_inputs import load_updated
        table = load_updated(args.updated_inputs, 'training', table, ROOT)
        feature_version = 'updated'
        updated_manifest_sha256 = hashlib.sha256((args.updated_inputs/'manifest.json').read_bytes()).hexdigest()
        course_groups_sha256 = json.loads((args.updated_inputs/'manifest.json').read_text()).get('course_groups_sha256')
    folds = grouped_folds(table)
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'training_requests': len(table), 'training_students': int(table.student.nunique()),
              'terms': sorted(table.term_code.astype(str).unique()), 'training_sha256': digest,
              'sklearn_version': sklearn.__version__, 'models': {},
              'feature_version':feature_version, 'updated_manifest_sha256':updated_manifest_sha256,
              'course_groups_sha256':course_groups_sha256}
    for name, columns in [('34', full), ('11', small)]:
        if name not in schemas:
            continue
        if args.selected:
            from model_selection import selection
        model, depth, scores = train_one(table, columns, folds, fixed_depth=selection()['recipe']['max_depth'] if args.selected else None)
        if args.selected:
            from model_selection import validate_selected
            validate_selected(model, report)
        model_path = args.output / f'tree_{name}_inputs_final.joblib'
        joblib.dump(model, model_path)
        report['models'][name] = {'inputs': len(columns), 'depth': depth,
            'grouped_validation_accuracy_by_depth': scores,
            'model_file': model_path.name, 'model_sha256': hashlib.sha256(model_path.read_bytes()).hexdigest()}
    (args.output / 'training_metadata.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()


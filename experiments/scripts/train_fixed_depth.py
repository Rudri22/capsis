"""Fit the predeclared depth-five diagnostic using training requests only.

All other baseline settings remain fixed. This command does not select a model
or replace existing artifacts. Results and fitted models stay in local-output.
"""

import _paths  # Resolve the independent system without moving its files.
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import pandas as pd
import sklearn

from train_from_organized import TRAINING, RELEASE, ROOT, EXPECTED_SHA256
from tune_trees import fit_artifact
from validate_updated_inputs import load_updated

PARAMETERS = dict(depth=5, leaf=5, weight='none', threshold=.7)


def train(output, version, updated_inputs=None):
    output = Path(output)
    raw = TRAINING.read_bytes()
    if hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest() != EXPECTED_SHA256:
        raise ValueError('Approved training data changed')
    table = pd.read_csv(TRAINING, dtype={'request_id': str, 'student': str}).set_index('request_id')
    if len(table) != 930 or table.student.nunique() != 470 or not table.index.is_unique:
        raise ValueError('Approved training cohort changed')
    updated_digest = None
    if version == 'updated':
        table = load_updated(Path(updated_inputs), 'training', table, ROOT)
        updated_digest = hashlib.sha256((Path(updated_inputs)/'manifest.json').read_bytes()).hexdigest()
    elif version != 'original':
        raise ValueError('Unknown feature version')
    release = json.loads(RELEASE.read_text())
    full = release['input_columns']
    used = {n['feature'].split('=', 1)[0] for n in release['nodes'] if 'feature' in n}
    small = [c for c in full if c in used]
    if len(full) != 34 or len(small) != 11:
        raise ValueError('Approved schemas changed')
    output.mkdir(parents=True, exist_ok=False)
    metadata = dict(training_sha256=hashlib.sha256(raw).hexdigest(),
        training_requests=930, training_students=470, feature_version=version,
        updated_manifest_sha256=updated_digest, sklearn_version=sklearn.__version__,
        experiment='Fixed depth five: only depth differs from the depth-four 34-input baseline; depth-five 11-input models are controls.',
        selection='Depth five was specified before this allocator experiment. No Fall outcomes select parameters.',
        models={})
    for name, columns in [('34', full), ('11', small)]:
        fitted = fit_artifact(table, columns, PARAMETERS)
        path = output/f'tree_{name}_inputs_final.joblib'
        joblib.dump(fitted, path)
        metadata['models'][name] = dict(inputs=len(columns), depth=5,
            parameters=PARAMETERS.copy(), model_file=path.name,
            model_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    (output/'training_metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(f'Fitted {version} 34/11 depth-five diagnostic on 930 training requests only')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--feature-version', choices=('original', 'updated'), required=True)
    p.add_argument('--updated-inputs', type=Path)
    a = p.parse_args()
    if a.feature_version == 'updated' and not a.updated_inputs:
        p.error('updated features require --updated-inputs')
    train(a.output, a.feature_version, a.updated_inputs)

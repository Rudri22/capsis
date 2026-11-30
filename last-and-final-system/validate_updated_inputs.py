"""Verify updated feature provenance and prevent outcome/cohort/schema changes."""
import hashlib
import json
from pathlib import Path
import pandas as pd
from updated_inputs import UPDATED_COLUMNS


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_updated(folder, cohort, original, root, *, run=None):
    folder,root=Path(folder),Path(root)
    manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    for name,expected in manifest['inputs'].items():
        if digest(root/name)!=expected:raise ValueError('Updated-input source changed')
    for name,expected in manifest['outputs'].items():
        if digest(folder/name)!=expected:raise ValueError('Updated-input output changed')
    if run is not None and digest(Path(run)/'features/manifest.json') != manifest['fall_feature_manifest_sha256']:
        raise ValueError('Updated inputs belong to a different Fall preparation')
    updated=pd.read_pickle(folder/('training_updated.pkl' if cohort=='training' else 'fall_updated.pkl'))
    if not original.index.equals(updated.index) or list(original.columns)!=list(updated.columns):
        raise ValueError('Updated-input cohort/order/schema changed')
    if manifest.get('course_groups_sha256'):
        from course_identity import config_digest, merge_course_features, archived_sections, GROUPED_COLUMNS
        if manifest['course_groups_sha256'] != config_digest():
            raise ValueError('Shared-course confirmation changed; rebuild updated inputs')
        if cohort == 'fall' and run is None:
            raise ValueError('Grouped Fall inputs need their prepared source run')
        request_path = folder/'training_sources/requests.csv' if cohort == 'training' else Path(run)/'sources/clean/requests.csv'
        requests=pd.read_csv(request_path,dtype=str,keep_default_na=False)
        expected,_=merge_course_features(original,requests,archived_sections(root))
        if not updated[list(GROUPED_COLUMNS)].equals(expected[list(GROUPED_COLUMNS)]):
            raise ValueError('Shared-course features differ from their verified source calculation')
        original=expected
    unchanged=[c for c in original if c not in UPDATED_COLUMNS]
    if not original[unchanged].equals(updated[unchanged]):
        raise ValueError('Updated inputs changed labels, identity, or unaffected inputs')
    return updated

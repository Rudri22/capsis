"""Explicit constant-category research comparator; never an approved tree replacement.

The constant category offers every request to the same constrained PR #53
allocator. It does not assert eligibility, change recorded labels or register
students. Missing evidence and capacity constraints still apply.
"""

import _paths  # Resolve the independent system without moving its files.
import argparse
import hashlib
import json
from pathlib import Path
import joblib
import pandas as pd
import sklearn
from sklearn.dummy import DummyClassifier
from decision_tree_model import Encoder,NEW_SECTION_BAR
from train_from_organized import TRAINING,RELEASE,EXPECTED_SHA256


def build(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    raw=TRAINING.read_bytes()
    if hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest()!=EXPECTED_SHA256:raise ValueError('Approved training file changed')
    table=pd.read_csv(TRAINING,dtype={'student':str,'request_id':str}).set_index('request_id')
    release=json.loads(RELEASE.read_text());full=release['input_columns']
    used={n['feature'].split('=',1)[0] for n in release['nodes'] if 'feature' in n};small=[c for c in full if c in used]
    report=dict(training_sha256=hashlib.sha256(raw).hexdigest(),feature_version='original',updated_manifest_sha256=None,
        training_requests=len(table),sklearn_version=sklearn.__version__,models={},
        baseline_type='Constant requested-section category, followed by unchanged constrained PR53 allocator. Not an approved predictive tree.',
        warning='This comparator bypasses learned category routing. It is a research baseline, not a recommendation to ignore staff review or evidence requirements.')
    for n,columns in [('34',full),('11',small)]:
        encoder=Encoder().fit(table,columns)
        # Use the actual labels to establish classes; no invented training labels.
        dummy=DummyClassifier(strategy='constant',constant='requested section')
        dummy.fit(encoder.transform(table),table.decision)
        artifact=dict(encoder=encoder,tree=dummy,inputs=columns,new_section_threshold=NEW_SECTION_BAR,
            model_role='research constant-category baseline only')
        path=output/f'tree_{n}_inputs_final.joblib';joblib.dump(artifact,path)
        report['models'][n]=dict(inputs=len(columns),model_file=path.name,model_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            constant_category='requested section')
    (output/'training_metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    build(p.parse_args().output)

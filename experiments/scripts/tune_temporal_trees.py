"""Select experimental trees using earlier-to-later training-term validation.

This is development selection, not an independent performance estimate. The
three training terms are used; no 202710 features, labels or results are loaded.
"""

import _paths  # Resolve the independent system without moving its files.
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.tree import DecisionTreeClassifier

from decision_tree_model import Encoder
from train_from_organized import TRAINING,RELEASE,EXPECTED_SHA256,ROOT
from tune_trees import configurations,metrics,select,fit_artifact,class_weight,probability_decisions


def temporal_splits(table):
    splits=[]
    for target in (202610,202620):
        valid=table[table.term_code.eq(target)]
        earlier=table[table.term_code.lt(target)]
        train=earlier[~earlier.student.isin(valid.student)]
        if train.empty or valid.empty or set(train.student)&set(valid.student):raise ValueError('Invalid temporal student boundary')
        if train.term_code.max()>=valid.term_code.min():raise ValueError('Training reaches the future validation term')
        splits.append((target,train,valid,len(earlier)-len(train)))
    return splits


def temporal_search(table,columns):
    grid=configurations();validation_parts=[];prediction_parts=[[] for _ in grid];folds=[]
    by_fit={}
    for i,c in enumerate(grid):by_fit.setdefault((c['depth'],c['leaf'],c['weight']),[]).append((i,c['threshold']))
    for target,train,valid,purged in temporal_splits(table):
        encoder=Encoder().fit(train,columns);x_train,x_valid=encoder.transform(train),encoder.transform(valid)
        for (depth,leaf,weight),destinations in by_fit.items():
            model=DecisionTreeClassifier(max_depth=depth,min_samples_leaf=leaf,class_weight=class_weight(weight,train.decision),random_state=0)
            model.fit(x_train,train.decision);prob=model.predict_proba(x_valid)
            for i,threshold in destinations:prediction_parts[i].append(probability_decisions(model,prob,threshold))
        validation_parts.append(valid)
        folds.append(dict(validation_term=target,training_requests=len(train),training_students=int(train.student.nunique()),
            validation_requests=len(valid),validation_students=int(valid.student.nunique()),
            purged_overlapping_training_requests=purged))
    validation=pd.concat(validation_parts)
    if not validation.index.is_unique:raise ValueError('Temporal validation duplicates a request')
    predictions=[np.concatenate(parts) for parts in prediction_parts]
    results=[dict(parameters=c,metrics=metrics(validation.decision,predictions[i])) for i,c in enumerate(grid)]
    return results,predictions,validation,folds


def train(output,version,updated_inputs=None):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    protocol={'version':1,'design':'Same previously declared 144-candidate grid. Earlier-to-later training terms 202520 -> 202610 and 202520+202610 -> 202620. Students in each validation term are removed from its earlier training data.',
        'selection':'Same macro-F1 selection and accuracy/erroneous-rejection guardrails as tune_trees.select, using temporal development predictions.',
        'warning':'Temporal development scores select parameters and are not independent test scores. Later Fall evaluation is retrospective. This phase follows a documented failed deeper-tree experiment; it must not be described as untouched validation.',
        'candidates':configurations()}
    text=json.dumps(protocol,indent=2);(output/'tuning_protocol.json').write_text(text,encoding='utf-8')
    digest=hashlib.sha256(text.encode()).hexdigest()
    raw=TRAINING.read_bytes()
    if hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest()!=EXPECTED_SHA256:raise ValueError('Approved training input changed')
    table=pd.read_csv(TRAINING,dtype={'student':str,'request_id':str}).set_index('request_id')
    if len(table)!=930 or table.student.nunique()!=470 or set(table.term_code.astype(str))!={'202520','202610','202620'}:
        raise ValueError('Training cohort changed')
    updated_digest=None
    if version=='updated':
        from validate_updated_inputs import load_updated
        table=load_updated(Path(updated_inputs),'training',table,ROOT)
        updated_digest=hashlib.sha256((Path(updated_inputs)/'manifest.json').read_bytes()).hexdigest()
    elif version!='original':raise ValueError('Invalid feature version')
    release=json.loads(RELEASE.read_text());full=release['input_columns']
    used={n['feature'].split('=',1)[0] for n in release['nodes'] if 'feature' in n};small=[c for c in full if c in used]
    if len(full)!=34 or len(small)!=11:raise ValueError('Approved schemas changed')
    report=dict(training_sha256=hashlib.sha256(raw).hexdigest(),training_requests=930,training_students=470,
        feature_version=version,updated_manifest_sha256=updated_digest,sklearn_version=sklearn.__version__,
        tuning_protocol_sha256=digest,validation_scheme='chronological student-purged development selection',models={},
        warning=protocol['warning'])
    for n,columns in [('34',full),('11',small)]:
        search,predicted,validation,folds=temporal_search(table,columns)
        b,c,eligible=select(search);parameters=search[c]['parameters']
        artifact=fit_artifact(table,columns,parameters);artifact['tuning_protocol_sha256']=digest
        path=output/f'tree_{n}_inputs_final.joblib';joblib.dump(artifact,path)
        report['models'][n]=dict(inputs=len(columns),depth=parameters['depth'],parameters=parameters,
            temporal_development_metrics=search[c]['metrics'],temporal_baseline_metrics=search[b]['metrics'],
            temporal_baseline_parameters=search[b]['parameters'],folds=folds,eligible_candidates=eligible,
            model_file=path.name,model_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        (output/f'search_{n}.json').write_text(json.dumps(search,indent=2),encoding='utf-8')
        pd.DataFrame({'request_id':validation.index,'student':validation.student.to_numpy(),
            'recorded_category':validation.decision.to_numpy(),'baseline_prediction':predicted[b],
            'candidate_prediction':predicted[c]}).to_csv(output/f'temporal_predictions_{n}.csv',index=False)
        print(json.dumps(dict(version=version,inputs=n,parameters=parameters,baseline=search[b]['metrics'],candidate=search[c]['metrics']),indent=2),flush=True)
    (output/'training_metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--feature-version',choices=('original','updated'),required=True)
    p.add_argument('--updated-inputs',type=Path)
    a=p.parse_args();train(a.output,a.feature_version,a.updated_inputs)

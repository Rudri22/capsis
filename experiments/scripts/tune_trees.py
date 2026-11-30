"""Training-only, nested student-grouped study of the approved 34/11 trees.

No Fall features, outcomes or allocation results are accepted by this command.
Selected candidates are experimental artifacts; existing fitted models stay intact.
"""

import _paths  # Resolve the independent system without moving its files.
import argparse
from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
import time

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.tree import DecisionTreeClassifier

from decision_tree_model import Encoder, NEW_SECTION_BAR, recommend
from train_from_organized import TRAINING, RELEASE, EXPECTED_SHA256, ROOT, grouped_folds

LABELS=('requested section','another section','new section','rejected')
DEPTHS=(2,3,4,5,6,8)
LEAVES=(3,5,10,20)
WEIGHTS=('none','moderate','balanced')
THRESHOLDS=(0.5,0.7)
PROTOCOL={
    'version':1,'labels':LABELS,'depths':DEPTHS,'min_samples_leaf':LEAVES,
    'class_weights':WEIGHTS,'new_section_thresholds':THRESHOLDS,
    'validation':'Outer student-grouped folds evaluate the whole tuning procedure; all parameter selection occurs within inner student-grouped folds.',
    'selection':'Maximum macro F1 among inner-CV candidates with accuracy at least the original depth-selected baseline and no more erroneous rejection predictions. Ties: fewer erroneous rejections, higher accuracy, shallower tree, larger leaf, less weighting, higher new-section threshold.',
    'baseline':'Depth selected from 2/3/4/5 by inner-CV accuracy, leaf 5, no weights, new-section threshold .7.',
    'final_selection':'Apply the same rule to grouped cross-validation of all 930 training rows, then fit the chosen candidate on those rows.',
    'eligibility_gate':'Nested macro F1 must improve; nested accuracy must not decline; nested erroneous rejection count must not increase. A failed gate does not overwrite or replace the baseline.',
    'fall':'No Fall features or labels enter parameter selection; prepared-data fingerprints may be checked. Later Fall scoring remains retrospective because those cases were previously inspected.',
    'unchanged':'Approved input schemas, identities, labels, missing-value handling, PR53 allocation engine, advisory clashes, prerequisite policy and staff-review rules stay unchanged.'}


def metrics(actual,predicted):
    actual=np.asarray(actual,dtype=object);predicted=np.asarray(predicted,dtype=object)
    if len(actual)!=len(predicted) or not len(actual):raise ValueError('Metrics require nonempty aligned predictions')
    if set(actual)-set(LABELS) or set(predicted)-set(LABELS):raise ValueError('Unexpected category')
    matrix=np.array([[np.sum((actual==a)&(predicted==p)) for p in LABELS] for a in LABELS],dtype=int)
    tp=np.diag(matrix);support=matrix.sum(axis=1);pred_count=matrix.sum(axis=0)
    recall=np.divide(tp,support,out=np.zeros(4,dtype=float),where=support!=0)
    f1=np.divide(2*tp,support+pred_count,out=np.zeros(4,dtype=float),where=(support+pred_count)!=0)
    return dict(requests=len(actual),correct=int(tp.sum()),accuracy=float(tp.sum()/len(actual)),
        macro_f1=float(f1.mean()),balanced_accuracy=float(recall[support>0].mean()),
        erroneous_rejections=int(np.sum((actual!='rejected')&(predicted=='rejected'))),
        per_category_recall=dict(zip(LABELS,map(float,recall))),confusion_matrix=matrix.tolist(),
        prediction_distribution=dict(Counter(map(str,predicted))))


def configurations():
    return [dict(depth=d,leaf=l,weight=w,threshold=t)
        for d,l,w,t in itertools.product(DEPTHS,LEAVES,WEIGHTS,THRESHOLDS)]


def class_weight(mode,y):
    if mode=='none':return None
    if mode=='balanced':return 'balanced'
    if mode!='moderate':raise ValueError('Unrecognized weight experiment')
    counts=Counter(y);n=len(y);k=len(counts)
    return {name:float((n/(k*count))**.5) for name,count in counts.items()}


def probability_decisions(model,probabilities,threshold):
    classes=list(model.classes_)
    if 'new section' not in classes:return np.asarray(classes,dtype=object)[probabilities.argmax(axis=1)]
    idx=classes.index('new section');other=probabilities.copy();other[:,idx]=-1
    fallback=np.asarray(classes,dtype=object)[other.argmax(axis=1)]
    return np.where(probabilities[:,idx]>=threshold,'new section',fallback).astype(object)


def validate_folds(table,folds):
    covered=np.zeros(len(table),dtype=int)
    for train,valid in folds:
        if set(train)&set(valid):raise ValueError('A request crosses a fold boundary')
        if set(table.iloc[train].student)&set(table.iloc[valid].student):raise ValueError('A student crosses a fold boundary')
        covered[valid]+=1
    if not np.all(covered==1):raise ValueError('Every training request must have one held-out prediction')


def candidate_search(table,columns,folds,grid=None):
    validate_folds(table,folds)
    grid=configurations() if grid is None else grid
    predictions=[np.full(len(table),None,dtype=object) for _ in grid]
    y=table.decision.to_numpy(dtype=object)
    by_fit={}
    for index,c in enumerate(grid):by_fit.setdefault((c['depth'],c['leaf'],c['weight']),[]).append((index,c['threshold']))
    for train_indices,valid_indices in folds:
        train,valid=table.iloc[train_indices],table.iloc[valid_indices]
        # The encoder sees only this training fold, including category frequency.
        encoder=Encoder().fit(train,columns)
        x_train,x_valid=encoder.transform(train),encoder.transform(valid)
        for (depth,leaf,weight),destinations in by_fit.items():
            model=DecisionTreeClassifier(max_depth=depth,min_samples_leaf=leaf,
                class_weight=class_weight(weight,train.decision),random_state=0)
            model.fit(x_train,train.decision)
            probabilities=model.predict_proba(x_valid)
            for destination,threshold in destinations:
                predictions[destination][valid_indices]=probability_decisions(model,probabilities,threshold)
    results=[]
    for i,c in enumerate(grid):
        if any(v is None for v in predictions[i]):raise ValueError('Missing out-of-fold prediction')
        results.append(dict(parameters=c,metrics=metrics(y,predictions[i])))
    return results,predictions


def select(results):
    baseline_candidates=[i for i,r in enumerate(results) if r['parameters']['depth'] in (2,3,4,5)
        and r['parameters']['leaf']==5 and r['parameters']['weight']=='none' and r['parameters']['threshold']==NEW_SECTION_BAR]
    if not baseline_candidates:raise ValueError('The original baseline must remain in the experiment')
    baseline=min(baseline_candidates,key=lambda i:(-results[i]['metrics']['accuracy'],results[i]['parameters']['depth']))
    ref=results[baseline]['metrics']
    eligible=[i for i,r in enumerate(results) if r['metrics']['accuracy']>=ref['accuracy']-1e-12
        and r['metrics']['erroneous_rejections']<=ref['erroneous_rejections']]
    def rank(i):
        m,c=results[i]['metrics'],results[i]['parameters']
        return (-m['macro_f1'],m['erroneous_rejections'],-m['accuracy'],c['depth'],-c['leaf'],WEIGHTS.index(c['weight']),-c['threshold'])
    return baseline,min(eligible,key=rank),len(eligible)


def fit_artifact(table,columns,parameters):
    encoder=Encoder().fit(table,columns)
    model=DecisionTreeClassifier(max_depth=parameters['depth'],min_samples_leaf=parameters['leaf'],
        class_weight=class_weight(parameters['weight'],table.decision),random_state=0)
    model.fit(encoder.transform(table),table.decision)
    return dict(encoder=encoder,tree=model,inputs=list(columns),new_section_threshold=parameters['threshold'])


def nested_study(table,columns,outer_folds,progress=None):
    validate_folds(table,outer_folds)
    baseline=np.full(len(table),None,dtype=object);candidate=baseline.copy();reports=[]
    for index,(train_indices,valid_indices) in enumerate(outer_folds):
        train,valid=table.iloc[train_indices],table.iloc[valid_indices]
        search,_=candidate_search(train,columns,grouped_folds(train))
        b,c,n=select(search)
        for target,choice in ((baseline,b),(candidate,c)):
            fitted=fit_artifact(train,columns,search[choice]['parameters'])
            target[valid_indices]=recommend(fitted['tree'],fitted['encoder'].transform(valid),threshold=fitted['new_section_threshold'])
        report=dict(outer_fold=index+1,training_requests=len(train),validation_requests=len(valid),
            baseline_parameters=search[b]['parameters'],candidate_parameters=search[c]['parameters'],
            baseline_inner_metrics=search[b]['metrics'],candidate_inner_metrics=search[c]['metrics'],eligible_candidates=n)
        reports.append(report)
        if progress:progress(index+1,len(outer_folds))
    if any(v is None for v in baseline) or any(v is None for v in candidate):raise ValueError('Nested validation incomplete')
    return dict(baseline=metrics(table.decision,baseline),candidate=metrics(table.decision,candidate),outer_folds=reports),baseline,candidate


def training_gate(baseline,candidate):
    return dict(macro_f1_improved=candidate['macro_f1']>baseline['macro_f1']+1e-12,
        accuracy_not_lower=candidate['accuracy']>=baseline['accuracy']-1e-12,
        erroneous_rejections_not_higher=candidate['erroneous_rejections']<=baseline['erroneous_rejections'])


def train(output,feature_version,updated_inputs=None):
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=False)
    raw=TRAINING.read_bytes();source_digest=hashlib.sha256(raw).hexdigest()
    if hashlib.sha256(raw.replace(b'\r\n',b'\n')).hexdigest()!=EXPECTED_SHA256:raise ValueError('Approved training file changed')
    table=pd.read_csv(TRAINING,dtype={'request_id':str,'student':str}).set_index('request_id')
    if len(table)!=930 or table.student.nunique()!=470 or not table.index.is_unique or set(table.term_code.astype(str))!={'202520','202610','202620'}:
        raise ValueError('Training cohort changed')
    updated_digest=None
    if feature_version=='updated':
        if updated_inputs is None:raise ValueError('Updated training requires its verified preparation')
        from validate_updated_inputs import load_updated
        table=load_updated(Path(updated_inputs),'training',table,ROOT)
        updated_digest=hashlib.sha256((Path(updated_inputs)/'manifest.json').read_bytes()).hexdigest()
    elif feature_version!='original':raise ValueError('Unexpected input version')
    release=json.loads(RELEASE.read_text(encoding='utf-8'));full=release['input_columns']
    used={node['feature'].split('=',1)[0] for node in release['nodes'] if 'feature' in node}
    small=[c for c in full if c in used]
    if len(full)!=34 or len(small)!=11 or set(full)&{'term_code','term_type','decision','student','request_id'}:
        raise ValueError('Approved feature schema changed')
    protocol_text=json.dumps(PROTOCOL,indent=2)
    (output/'tuning_protocol.json').write_text(protocol_text,encoding='utf-8')
    protocol_digest=hashlib.sha256(protocol_text.encode()).hexdigest()
    folds=grouped_folds(table)
    report=dict(training_requests=len(table),training_students=int(table.student.nunique()),
        training_sha256=source_digest,feature_version=feature_version,updated_manifest_sha256=updated_digest,
        sklearn_version=sklearn.__version__,models={},selection_data='930 training requests only; no Fall features or labels used for selection',
        tuning_protocol_sha256=protocol_digest,training_class_counts=table.decision.value_counts().to_dict(),
        warning='All generated artifacts remain experimental; existing baseline artifacts and inference defaults are preserved. Historical feature limitations remain.')
    for name,columns in [('34',full),('11',small)]:
        start=time.perf_counter()
        print(f'{feature_version} {name}: nested training-only validation',flush=True)
        nested,bp,cp=nested_study(table,columns,folds,
            lambda i,n:print(f'{feature_version} {name}: validated outer fold {i}/{n}',flush=True))
        final_search,_=candidate_search(table,columns,folds)
        baseline,chosen,eligible=select(final_search)
        parameters=final_search[chosen]['parameters']
        artifact=fit_artifact(table,columns,parameters)
        artifact['tuning_protocol_sha256']=protocol_digest
        model_path=output/f'tree_{name}_inputs_final.joblib';joblib.dump(artifact,model_path)
        gates=training_gate(nested['baseline'],nested['candidate'])
        item=dict(inputs=len(columns),depth=parameters['depth'],parameters=parameters,
            grouped_validation_accuracy_by_depth={str(parameters['depth']):final_search[chosen]['metrics']['accuracy']},
            selected_grouped_metrics=final_search[chosen]['metrics'],nested_validation=nested,
            training_guardrails=gates,training_gate_passed=all(gates.values()),
            final_baseline_parameters=final_search[baseline]['parameters'],
            final_baseline_metrics=final_search[baseline]['metrics'],eligible_candidates=eligible,
            candidate_count=len(final_search),model_file=model_path.name,
            model_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest(),elapsed_seconds=round(time.perf_counter()-start,2))
        report['models'][name]=item
        (output/f'search_{name}.json').write_text(json.dumps(final_search,indent=2),encoding='utf-8')
        pd.DataFrame({'request_id':table.index,'student':table.student.to_numpy(),
            'recorded_training_category':table.decision.to_numpy(),'baseline_nested_prediction':bp,
            'candidate_nested_prediction':cp}).to_csv(output/f'nested_predictions_{name}.csv',index=False)
        print(json.dumps({'version':feature_version,'inputs':name,'parameters':parameters,
            'nested_baseline':nested['baseline'],'nested_candidate':nested['candidate'],
            'training_gate_passed':item['training_gate_passed']},indent=2),flush=True)
    (output/'training_metadata.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--feature-version',choices=('original','updated'),required=True)
    parser.add_argument('--updated-inputs',type=Path)
    args=parser.parse_args();train(args.output,args.feature_version,args.updated_inputs)

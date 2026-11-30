"""Compare both training experiments with the corrected frozen baseline."""
import hashlib
import html
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

BASE=Path(__file__).resolve().parent.parent
ROOT=BASE/'work/capsis'
RUN=ROOT/'local-output/final-comparison'
STUDY=ROOT/'local-output/tree-improvement'
sys.path.insert(0,str(ROOT/'last-and-final-system'))
from tune_trees import metrics
from department_study import preferences,placement_counts


def evaluate():
    read=lambda p:pd.read_csv(p,dtype=str,keep_default_na=False)
    tables={};reports={};training={}
    for phase in ('baseline','grouped-tuned','temporal-tuned'):
        for version in ('original','updated'):
            if phase=='baseline':folder=ROOT/'local-output/capacity-corrected'/version;model_folder=RUN/version/'models'
            elif phase=='grouped-tuned':folder=STUDY/version/'results';model_folder=STUDY/version/'models'
            else:folder=STUDY/('temporal-'+version)/'results';model_folder=STUDY/('temporal-'+version)/'models'
            report=json.loads((folder/'fall_final_system_replay.json').read_text())
            assert report['capacity_basis']=='archived_counts_minus_selected_cohort_v1'
            meta=json.loads((model_folder/'training_metadata.json').read_text())
            for n in ('34','11'):
                key=f'{phase}/{version}-{n}'
                tables[key]=read(folder/f'fall_{n}_system_results.csv').set_index('request_id')
                reports[key]=report
                training[key]=meta['models'][n]
                audit=json.loads((folder/f'capacity_audit_{n}.json').read_text())
                assert all(audit[s]['checked'] and audit[s]['additional_room_capacity_violations']==0 for s in ('main','historical_expansion_scenario'))
    comparator=STUDY/'allocator-baseline/results'
    tables['allocator-only/original-34']=read(comparator/'fall_34_system_results.csv').set_index('request_id')
    reports['allocator-only/original-34']=json.loads((comparator/'fall_final_system_replay.json').read_text())
    training['allocator-only/original-34']={'depth':0,'parameters':{'constant_category':'requested section; research comparator'}}
    audit=json.loads((comparator/'capacity_audit_34.json').read_text())
    assert all(audit[s]['checked'] and audit[s]['additional_room_capacity_violations']==0 for s in ('main','historical_expansion_scenario'))
    first=tables['baseline/updated-34']
    assert all(t.index.equals(first.index) and t[['student','course','recorded_tree_label','recorded_placed_crn']].equals(first[['student','course','recorded_tree_label','recorded_placed_crn']]) for t in tables.values())
    assert len(first)==188
    assert len({r['capacity_reconciliation']['snapshot_sha256'] for r in reports.values()})==1
    source=read(ROOT/'last_final_data/allocator data.csv')
    section=source[source.term_code.eq('202710')].set_index('crn')
    requests=read(RUN/'original/sources/clean/requests.csv').set_index('request_id').loc[first.index]
    corrections=set(read(ROOT/'last_final_data/other data/request corrections.csv').request_id)
    pref=preferences(requests,section,corrections)
    snapshot=read(ROOT/'local-output/capacity-corrected/updated/capacity_snapshot.csv').set_index('crn')
    background=pd.to_numeric(snapshot.protected_background)
    physical_reference=json.loads((ROOT/'local-output/department-study-verified/department_comparison.json').read_text())
    rooms=physical_reference['physical_room_intervals']
    scope=section[section.course.isin(first.course)].copy()
    capacities=pd.to_numeric(scope.published_capacity_used)
    valid_pub=capacities.gt(0)
    summary={};details=[]
    dept=first.copy();dept['proposed_crn']=dept.recorded_placed_crn.where(dept.recorded_outcome.str.startswith('placed'),'')
    for key,table in [('department',dept),*tables.items()]:
        counts=placement_counts(table,'proposed_crn')
        loads=background+counts.reindex(background.index,fill_value=0)
        per_section={}
        for crn in scope.index:
            used=[r for r in rooms if crn in r['crns']]
            if used:per_section[crn]=max(loads.reindex(r['crns']).sum()/r['capacity'] for r in used)
        physical_gaps=[];published_gaps=[]
        for _,rows in scope.groupby('course'):
            if len(rows)<2:continue
            if set(rows.index)<=set(per_section):
                values=[per_section[c] for c in rows.index];physical_gaps.append(max(values)-min(values))
            if valid_pub.reindex(rows.index).all():
                rates=loads.reindex(rows.index)/capacities.reindex(rows.index)
                published_gaps.append(float(rates.max()-rates.min()))
        placed=table.proposed_crn.ne('')
        requested=sum(r.proposed_crn in pref[rid]['choices'] for rid,r in table.iterrows())
        entry=dict(proposals=int(placed.sum()),staff_review=None if key=='department' else int(table.staff_review.ne('').sum()),
            verifiable_requested_sections=requested,known_preferences=sum(bool(v['choices']) for v in pref.values()),
            physical_room_gap=float(np.mean(physical_gaps)),physical_balance_courses=len(physical_gaps),
            published_section_gap=float(np.mean(published_gaps)),published_balance_courses=len(published_gaps),
            students_with_all_selected_requests_placed=int(placed.groupby(table.student).all().sum()))
        if key!='department':
            entry.update(tree_metrics=metrics(table.recorded_tree_label,table.tree_prediction),
                parameters=training[key].get('parameters',{'depth':training[key]['depth'],'leaf':5,'weight':'none','threshold':.7}),
                training_gate_passed=training[key].get('training_gate_passed'),
                additional_modeled_room_violations=0)
        summary[key]=entry
    for key,table in tables.items():
        phase,configuration=key.split('/')
        original=tables['baseline/'+configuration]
        for rid,row in table.iterrows():
            if phase=='baseline':continue
            details.append(dict(phase=phase,configuration=configuration,request_id=rid,student=row.student,course=row.course,
                department_category=row.recorded_tree_label,baseline_tree_prediction=original.loc[rid,'tree_prediction'],
                candidate_tree_prediction=row.tree_prediction,baseline_proposed_crn=original.loc[rid,'proposed_crn'],
                candidate_proposed_crn=row.proposed_crn,baseline_staff_review=original.loc[rid,'staff_review'],
                candidate_staff_review=row.staff_review,changed=any([row.tree_prediction!=original.loc[rid,'tree_prediction'],
                row.proposed_crn!=original.loc[rid,'proposed_crn'],row.staff_review!=original.loc[rid,'staff_review']])) )
    nested={}
    for version in ('original','updated'):
        meta=json.loads((STUDY/version/'models/training_metadata.json').read_text())
        for n,item in meta['models'].items():
            nested[version+'-'+n]=dict(baseline=item['nested_validation']['baseline'],candidate=item['nested_validation']['candidate'],
                eligibility_gate=item['training_guardrails'],gate_passed=item['training_gate_passed'])
    result=dict(summary=summary,nested_training_results=nested,
        forward_audit=json.loads((STUDY/'forward-audit/temporal_validation.json').read_text()),
        status='Experimental studies completed; no fitted baseline or inference default replaced.',
        capacity_basis='archived_counts_minus_selected_cohort_v1',
        capacity_snapshot_sha256=next(iter(reports.values()))['capacity_reconciliation']['snapshot_sha256'],
        notes=['All 12 tree plans and the constant-category allocator comparator use identical 188 requests and the same corrected background population.',
            'The allocator comparator sends a constant requested-section category into the unchanged constrained allocator. It does not establish prerequisite or other missing eligibility evidence and is not an approved tree replacement.',
            'Phase 1: 144 candidates per schema/version; parameters selected only within grouped training folds. Nested outer folds evaluate the whole selection procedure.',
            'Phase 2: same 144 candidates selected using chronological training-term development predictions. These development scores are used for selection and are not independent estimates.',
            'Fall was already examined. Both experimental phases are reported; no claim of untouched test performance or guaranteed improvement is made.',
            'Some original and updated features rely on historical reconstruction; the archive and request-time provenance limitations have not been resolved by tuning.',
            'Requested-section fulfillment and physical room balance are compared in addition to category agreement. Room gaps use the same 23-course recorded physical-room diagnostic; they remain conditional estimates.',
            'Existing baselines and defaults remain intact. Failure to improve the full system is not hidden by better development scores.'])
    (STUDY/'study_summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    (STUDY/'changed_requests.json').write_text(json.dumps(details,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))
    return result,details


if __name__=='__main__':evaluate()

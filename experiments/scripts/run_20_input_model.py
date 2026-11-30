"""EXPERIMENT ONLY: Karen's revised course-aware model ("20 input model").

Selected 11 inputs plus the seven revised competition/capacity inputs in
input_20_features.py (features 4 and 8 removed at Karen's instruction), so the
model has 18 inputs. Same fixed depth-five recipe; the unchanged
tree-extension system is replayed. No promotion, commits or pushes.
"""
import _paths
import argparse
from collections import Counter
from dataclasses import asdict, is_dataclass
import hashlib
import html
import json
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier

import system
from input_20_features import build, FEATURES, EXTRA_INPUTS, openings_table, timetables
import request_notes
from course_identity import equivalent_crns
from decision_tree_model import Encoder, recommend
from evaluate_depth_comparison import read, preferences, score_plan, transitions
from model_selection import DEFAULT_MODELS, selection
from validate_updated_inputs import load_updated

ROOT, SYSTEM = _paths.ROOT, _paths.SYSTEM
MODEL_ID = 'revised_20_input_model'
SELECTED_ID = 'selected_11'
BASE_LABELS = {
    'major':'Student major', 'class_level':'Student academic class level',
    'submit_rank':'Relative submission position in the term', 'course_level':'Course level',
    'sections_of_course':'Number of physical sections in the course',
    'n_clash_free_options':'Options observed to be clash-free after preliminary checks',
    'course_total_requests_per_seat':'Course requests per combined published seat',
    'asked_fill_rank':'Requested section earlier-demand rank',
    'asked_room_seats_left_at_open':'Shared room space at opening for the requested section',
    'asked_section_registered_requesters':'Other requesters registered in the requested section (scaled)',
    'course_unmet_room':'Course requests minus shared room space at opening',
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def signature(kwargs):
    def serial(value):
        if is_dataclass(value):return asdict(value)
        if hasattr(value,'item'):return value.item()
        raise TypeError(type(value).__name__)
    fields = ['term_code','requests','options','resources','resource_term_code',
              'historical_course_limits','approved_section_expansions','manual_choices','section_course_groups']
    return hashlib.sha256(json.dumps({k:kwargs.get(k) for k in fields},
        sort_keys=True,default=serial).encode()).hexdigest()


def fit(table, inputs):
    recipe=selection()['recipe']
    encoder=Encoder().fit(table,inputs)
    tree=DecisionTreeClassifier(max_depth=recipe['max_depth'],
        min_samples_leaf=recipe['min_samples_leaf'],class_weight=recipe['class_weight'],random_state=recipe['random_state'])
    tree.fit(encoder.transform(table[inputs]),table.decision)
    return dict(encoder=encoder,tree=tree,inputs=list(inputs),
        new_section_threshold=recipe['new_section_threshold'],role=MODEL_ID)


def predict(fitted, features):
    columns=fitted['inputs']
    if list(features.columns)!=columns or not features.index.is_unique:
        raise ValueError('Experimental prediction requires the exact labeled input contract')
    return pd.Series(recommend(fitted['tree'],fitted['encoder'].transform(features),
        threshold=fitted['new_section_threshold']),index=features.index,name='tree_decision')


def label_provenance(table, decisions):
    """Preserve reference labels while exposing indirect evidence and unmatched sources."""
    if decisions.request_id.duplicated().any():raise ValueError('Duplicate decision evidence')
    source=decisions.set_index('request_id').reindex(table.index)
    out=pd.DataFrame(index=table.index)
    out['reference_category']=table.decision
    out['existing_label_review_flag']=table.label_flagged.astype(bool)
    for column in ['label_source','label_confidence','section_from','schedule_disagrees','outcome']:
        out['raw_evidence_'+column]=source[column]
    out['raw_evidence_matched']=out.raw_evidence_outcome.notna()
    raw_category=out.raw_evidence_outcome.map({'placed_requested':'requested section',
        'placed_alternative':'another section','placed_new_section':'new section','rejected':'rejected'})
    out['reference_differs_from_raw_category']=out.reference_category.ne(raw_category).where(raw_category.notna())
    summary=dict(requests=len(out),existing_label_review_flags=int(out.existing_label_review_flag.sum()),
        matched_source_decisions=int(out.raw_evidence_matched.sum()),
        unmatched_source_decisions=int((~out.raw_evidence_matched).sum()),
        raw_evidence_source_counts=source.label_source.fillna('unmatched source').value_counts().to_dict(),
        raw_evidence_confidence_counts=source.label_confidence.fillna('unmatched source').value_counts().to_dict(),
        reference_categories_differing_from_raw_evidence=int(out.reference_differs_from_raw_category.eq(True).sum()),
        note='Reference categories are the preserved approved targets, not a fresh human certification. Existing flags mark schedule-derived or assumed-section evidence. Raw evidence categories may differ after existing preparation rules; a difference is not automatically an error. Confidence describes the source parser, not independent staff validation.')
    return out,summary


def labeled_tree(fitted, encoded_columns):
    """Label missing-value routes and the actual 0.70 new-section decision rule."""
    tree=fitted['tree'].tree_;classes=list(fitted['tree'].classes_)
    catalog={**BASE_LABELS,**{key:value['label'] for key,value in FEATURES.items()}}
    nodes=[];lines=['EXPERIMENT ONLY: revised 20-input model (18 inputs); selected model unchanged.']
    def visit(node,depth):
        probabilities=tree.value[node][0].astype(float)
        probabilities=probabilities/probabilities.sum()
        item=dict(node=int(node),training_requests=int(tree.n_node_samples[node]),
            class_probabilities={label:float(value) for label,value in zip(classes,probabilities)})
        if tree.children_left[node]==tree.children_right[node]:
            eligible=[i for i,label in enumerate(classes) if label!='new section']
            decision=(classes[int(np.argmax(probabilities))] if 'new section' not in classes else
                'new section' if probabilities[classes.index('new section')]>=fitted['new_section_threshold'] else
                classes[max(eligible,key=lambda i:probabilities[i])])
            item.update(kind='leaf',thresholded_prediction=decision)
            lines.append('  '*depth+f'Predict {decision}; training requests={item["training_requests"]}')
        else:
            column=encoded_columns[tree.feature[node]];key=column.split('=',1)[0]
            missing_left=bool(tree.missing_go_to_left[node])
            item.update(kind='split',encoded_input=column,input_label=catalog[key],
                threshold=float(tree.threshold[node]),missing_goes_to='left' if missing_left else 'right',
                left=int(tree.children_left[node]),right=int(tree.children_right[node]))
            lines.append('  '*depth+f'{catalog[key]} [{column}] <= {tree.threshold[node]:.8g}; missing goes '+item['missing_goes_to'])
        nodes.append(item)
        if item['kind']=='split':
            visit(tree.children_left[node],depth+1)
            lines.append('  '*depth+'Otherwise:')
            visit(tree.children_right[node],depth+1)
    visit(0,0)
    return nodes,'\n'.join(lines)+'\n'


def chronology(table, inputs_by_arm):
    """Train on earlier terms only; purge students also present in validation."""
    terms=sorted(table.term_code.astype(str).unique())
    records=[]
    for term in terms[1:]:
        valid=table[table.term_code.astype(str).eq(term)]
        earlier=table[table.term_code.astype(str).lt(term)]
        train=earlier[~earlier.student.isin(set(valid.student))]
        if train.empty or set(train.student)&set(valid.student):
            raise ValueError('Chronological validation has no independent training students')
        record=dict(validation_term=term,earlier_requests=len(earlier),
            training_requests_after_student_purge=len(train),validation_requests=len(valid),models={})
        for arm,columns in inputs_by_arm.items():
            model=fit(train,columns)
            pred=predict(model,valid[columns])
            record['models'][arm]=dict(correct=int(pred.eq(valid.decision).sum()),
                accuracy=float(pred.eq(valid.decision).mean()))
        records.append(record)
    return records


def prepare(run, updated, output):
    original=pd.read_csv(ROOT/'last_final_data/34 input clean data.csv',dtype={'request_id':str,'student':str}).set_index('request_id')
    train=load_updated(updated,'training',original,ROOT)
    fall=load_updated(updated,'fall',pd.read_pickle(run/'features/fall_tree_inputs.pkl'),ROOT,run=run)
    if len(train)!=930 or train.student.nunique()!=470 or len(fall)!=188 or fall.student.nunique()!=145:
        raise ValueError('Approved cohorts changed')
    train_requests=read(updated/'training_sources/requests.csv')
    fall_requests=read(run/'sources/clean/requests.csv')
    overrides=pd.concat([read(updated/'training_sources/overrides.csv'),read(run/'sources/clean/overrides.csv')])
    requested={(str(t),c) for t,c in pd.concat([train_requests,fall_requests])[['term_code','course']].itertuples(index=False)}
    from course_identity import course_key
    openings=openings_table(ROOT,{t for t,_ in requested},overrides)
    wanted={(t,course_key(t,c)) for t,c in requested}
    openings=openings[[k in wanted for k in zip(openings.term_code,openings.course)]].reset_index(drop=True)
    openings.to_csv(output/'feature-1-resis-vs-overrides.csv',index=False)
    notes_dir=request_notes.extract(output/'_department-workbooks')
    frame=pd.read_pickle(run/'features/fall_option_frame.pkl')
    fall_candidates=frame[frame.request_id.isin(fall.index)&~frame.is_new_section_option.astype(bool)][['request_id','term_code','option_id']].drop_duplicates()
    meet=lambda p:pd.read_csv(p,dtype={'crn':str,'term_code':str})
    cohorts={'training':(train,train_requests,read(updated/'training_sources/sections.csv')[['term_code','course','crn']],
                         read(updated/'training_candidates.csv'),json.loads((updated/'training_checks.json').read_text()),
                         meet(updated/'training_sources/meetings.csv'),timetables(ROOT/'last_final_data/training data time tables.csv')),
             'fall':(fall,fall_requests,read(run/'sources/clean/sections.csv')[['term_code','course','crn']],
                     fall_candidates,json.loads((updated/'fall_checks.json').read_text()),
                     meet(run/'sources/clean/meetings.csv'),timetables(ROOT/'last_final_data/testing data timetables.csv'))}
    additions={};audits={};notes={}
    for name,(table,req,inv,cand,chk,meetings,tt) in cohorts.items():
        notes[name],unlinked=request_notes.link(req,notes_dir)
        unlinked.to_csv(output/f'private-{name}-unlinked-workbook-rows.csv',index=False)
        additions[name],audits[name]=build(table,req,inv,cand,chk,meetings,tt,openings,notes[name])
        additions[name].to_csv(output/f'private-{name}-competition-features.csv',index_label='request_id')
        audits[name].join(notes[name]).to_csv(output/f'private-{name}-feature-evidence.csv',index_label='request_id')
    base=selection()['inputs'];columns=base+EXTRA_INPUTS
    if len(columns)!=18 or len(set(columns))!=18:
        raise ValueError('Expected eleven selected inputs and seven revised inputs')
    tables={}
    for name,table in [('training',train),('fall',fall)]:
        tables[name]=pd.concat([table.drop(columns=EXTRA_INPUTS,errors='ignore'),additions[name]],axis=1)
        tables[name][columns].to_csv(output/f'private-{name}-model-inputs.csv',index_label='request_id')
        # Reference labels and their evidence are separate from model-facing inputs.
    label_audit={}
    for name,table,decisions in [('training',train,read(updated/'training_sources/decisions.csv')),
                                 ('fall',fall,read(run/'sources/clean/decisions.csv'))]:
        labeled,label_audit[name]=label_provenance(table,decisions)
        labeled.to_csv(output/f'private-{name}-reference-label-provenance.csv',index_label='request_id')
    dump(output/'reference-label-audit.json',label_audit)
    catalog=[]
    for column in columns:
        item=dict(input=column,role='EXPERIMENTAL ADDITION' if column in FEATURES else 'EXISTING SELECTED INPUT',
            **(FEATURES[column] if column in FEATURES else dict(label=BASE_LABELS[column],
                source='Unchanged verified selected 11-input preparation; see SELECTED_MODEL.md.',unknown='Original missing values remain unknown.')))
        for name in tables:
            item[name+'_missing']=int(tables[name][column].isna().sum())
        catalog.append(item)
    dump(output/'feature-catalog.json',catalog)
    sources=[updated/'manifest.json',updated/'training_updated.pkl',updated/'fall_updated.pkl',
        updated/'training_sources/requests.csv',updated/'training_sources/sections.csv',
        updated/'training_sources/overrides.csv',updated/'training_sources/meetings.csv',
        updated/'training_candidates.csv',updated/'training_checks.json',updated/'fall_checks.json',
        run/'sources/clean/requests.csv',run/'sources/clean/sections.csv',run/'sources/clean/overrides.csv',
        run/'sources/clean/meetings.csv',run/'features/fall_option_frame.pkl',
        ROOT/'last_final_data/other data/resis source tables.zip',ROOT/'last_final_data/real department data.zip',
        ROOT/'last_final_data/training data time tables.csv',ROOT/'last_final_data/testing data timetables.csv']
    dump(output/'feature-source-fingerprints.json',{str(p.relative_to(ROOT)):digest(p) for p in sources})
    return tables,columns,catalog,openings,audits,notes


def replay(run,updated,output,*,extra=None,model=None,artifact=None,inputs=None):
    """Research adapter only. Core selected predictor and contract stay unchanged."""
    original_run=system.run_system
    captured=[]
    def wrapped_run(**kwargs):
        captured.append(signature(kwargs))
        if model is not None:
            kwargs['features']=pd.concat([kwargs['features'],extra.loc[kwargs['features'].index]],axis=1)[inputs]
            kwargs['model_artifact']=artifact
            kwargs['features'].to_csv(output/'private-actual-experimental-tree-inputs.csv',index_label='request_id')
        return original_run(**kwargs)
    def experimental_predict(features,artifact_path=None):
        if Path(artifact_path)!=artifact:
            raise ValueError('Experimental adapter received the wrong artifact')
        return predict(model,features)
    argv=[str(SYSTEM/'run_prepared_fall.py'),'--run',str(run),'--updated-inputs',str(updated),
          '--models',str(DEFAULT_MODELS),'--schema','11','--results-output',str(output)]
    with patch.object(system,'run_system',wrapped_run),patch.object(sys,'argv',argv):
        if model is None:
            runpy.run_path(str(SYSTEM/'run_prepared_fall.py'),run_name='__main__')
        else:
            with patch.object(system,'predict',experimental_predict):
                runpy.run_path(str(SYSTEM/'run_prepared_fall.py'),run_name='__main__')
    if len(captured)!=1:raise ValueError('Expected exactly one full-cohort execution')
    # Remove the shared runner's reference-schema labels from experimental outputs.
    if model is not None:
        for filename in list(output.iterdir()):
            if filename.name=='tree_inputs_11.csv':
                filename.rename(output/'private-selected-reference-inputs.csv')
            elif filename.name=='input_quality_11.json':
                filename.rename(output/'selected-reference-input-quality.json')
            elif '_11' in filename.name:
                filename.rename(output/filename.name.replace('_11','_course_aware_20'))
        p=output/'fall_final_system_replay.json';report=json.loads(p.read_text())
        report['models'][MODEL_ID]=report['models'].pop('11')
        report.update(experiment_role='EXPERIMENT ONLY: revised 20-input model (18 inputs), unchanged tree-extension allocation',
            actual_model_sha256=digest(artifact),actual_model_file=artifact.name,actual_model_inputs=inputs,
            selected_model_promoted=False,
            compatibility_runner_note='Shared runner reference metadata is for the eleven-input control. Actual experimental artifact and inputs are labeled here.')
        dump(p,report)
    return captured[0]


def summarize(folder,arm,requests,choices,sections,snapshot,rooms,offered):
    suffix='11' if arm==SELECTED_ID else 'course_aware_20'
    table=read(folder/f'fall_{suffix}_system_results.csv').set_index('request_id')
    report=json.loads((folder/'fall_final_system_replay.json').read_text())
    entry=report['models']['11' if arm==SELECTED_ID else MODEL_ID]
    score=score_plan(table,choices,sections,snapshot,rooms)
    capacity=json.loads((folder/f'capacity_audit_{suffix}.json').read_text())
    for key in ['main','historical_expansion_scenario']:
        if not capacity[key]['checked'] or capacity[key]['additional_room_capacity_violations']:
            raise ValueError('Room constraint audit failed')
    if not entry['optimizer']['optimal'] or not entry['historical_expansion_scenario']['optimizer']['optimal']:
        raise ValueError('Stage optimum not established')
    ext=json.loads((folder/f'tree_extension_{suffix}.json').read_text())
    expected={rid for rid,route in ext['routes'].items() if route in {'another section','joker'}}
    if expected!=set(ext['allocator_input_request_ids']) or len(ext['routes'])!=188:
        raise ValueError('Allocator boundaries or full-cohort accounting failed')
    if set(ext['requested_stage_request_ids'])!={rid for rid,route in ext['routes'].items() if route=='requested section'}:
        raise ValueError('Requested recommendations entered the wrong stage')
    for rid,row in table.iterrows():
        source=requests.loc[rid]
        import re
        joker=bool(re.fullmatch(r'all\s+sec(?:tions?)?\.?',source.requested_crn_raw.strip(),flags=re.I))
        route='joker' if joker else row.tree_prediction
        if route!=row.pipeline_route or route!=ext['routes'][rid]:
            raise ValueError('Joker/category routing changed')
        if not row.proposed_crn:continue
        wanted=(set(re.findall(r'(?<!\d)\d{5}(?!\d)',source.requested_crn_raw))&offered[rid])|({source.requested_crn} if source.requested_crn else set())
        if row.proposed_crn not in offered[rid]:raise ValueError('A proposed section was not offered')
        if route=='requested section' and (len(wanted)!=1 or row.proposed_crn not in wanted):
            raise ValueError('A requested CRN changed in the fixed path')
        if route=='another section' and any(row.proposed_crn in equivalent_crns('202710',c) for c in wanted):
            raise ValueError('An alternative used the requested physical section')
        if route in {'new section','rejected'}:raise ValueError('A nonjoker review category received a placement')
    for crn,count in Counter(table.proposed_crn[table.proposed_crn.ne('')]).items():
        source=sections.loc[crn];background=float(snapshot.loc[crn,'protected_background'])
        cap=float(source.published_capacity_used);allowance=float(source.section_historical_over_capacity)
        budget=max(0,cap-background)+max(0,allowance-max(0,background-cap))
        if count>budget+1e-9:raise ValueError('Code-specific registration quota was exceeded')
    proposed=table.proposed_crn.ne('')
    fixed=table.pipeline_route.eq('requested section')
    score.update(requests_without_suggestion=int((~proposed).sum()),
        requested_route_requests=int(fixed.sum()),requested_route_without_suggestion=int((fixed&~proposed).sum()),
        requested_capacity_reviews=int((fixed&~proposed&table.staff_review.str.startswith('No fixed requested-section reservation')).sum()),
        suggestions_also_requiring_review=int((proposed&table.staff_review.ne('')).sum()),
        students_with_combined_new_proposal_overlaps=entry['combined_timetable']['students_with_overlaps'],
        known_clashing_suggestions=int(table.effective_clash.eq('True').sum()),
        unknown_effective_clash_suggestions=int((proposed&~table.effective_clash.isin(['True','False'])).sum()),
        route_counts=ext['route_counts'],allocator_input_requests=len(expected),
        stage_optima_established=True,shared_room_checks_passed=True,
        registration_quota_checks_passed=True,route_and_requested_crn_checks_passed=True)
    if score['balance']['physical_balance_courses']!=20:
        raise ValueError('Shared physical-course balance scope changed')
    return table,score


def evaluate(output,run,chronological,catalog,protocol):
    selected_folder=output/SELECTED_ID;candidate_folder=output/MODEL_ID
    selected=read(selected_folder/'fall_11_system_results.csv').set_index('request_id')
    requests=read(run/'sources/clean/requests.csv').set_index('request_id').loc[selected.index]
    sections=read(ROOT/'last_final_data/allocator data.csv');sections=sections[sections.term_code.eq('202710')].set_index('crn')
    choices=preferences(requests,sections,set(read(ROOT/'last_final_data/other data/request corrections.csv').request_id))
    snapshot=read(selected_folder/'capacity_snapshot.csv').set_index('crn')
    rooms=json.loads((selected_folder/'room_resource_inventory.json').read_text())
    frame=pd.read_pickle(run/'features/fall_option_frame.pkl')
    frame=frame[frame.request_id.isin(selected.index)&~frame.is_new_section_option.astype(bool)]
    offered={rid:set(group.option_id.astype(str)) for rid,group in frame.groupby('request_id')}
    tables={};scores={}
    for arm in [SELECTED_ID,MODEL_ID]:
        folder=output/arm
        for filename in ['capacity_snapshot.csv','room_resource_inventory.json']:
            if digest(folder/filename)!=digest(selected_folder/filename):
                raise ValueError('Replay capacities differ between models')
        tables[arm],scores[arm]=summarize(folder,arm,requests,choices,sections,snapshot,rooms,offered)
    a,b=tables[SELECTED_ID],tables[MODEL_ID]
    facts=['student','course','requested_crn','recorded_tree_label','recorded_outcome','recorded_placed_crn']
    if not a.index.equals(b.index) or not a[facts].equals(b[facts]):raise ValueError('Evaluation identities/labels changed')
    previous=ROOT/'local-output/tree-extension/final-results/fall_11_system_results.csv'
    if previous.exists():
        old=read(previous).set_index('request_id')
        if not old['tree_prediction'].equals(a['tree_prediction']):
            raise ValueError('Selected control did not reproduce its prior tree predictions')
        if (old.proposed_crn.ne('').sum(),old.staff_review.ne('').sum())!=(a.proposed_crn.ne('').sum(),a.staff_review.ne('').sum()):
            raise ValueError('Selected control did not reproduce its prior suggestion and review totals')
    change=transitions(a,b,choices)
    private=a[['student','course','recorded_tree_label','recorded_placed_crn']].rename(columns={
        'recorded_tree_label':'reference_category','recorded_placed_crn':'recorded_department_crn'})
    for arm,table in tables.items():
        for col in ['tree_prediction','proposed_crn','staff_review','pipeline_route']:
            private[arm+'__'+col]=table[col]
    private.to_csv(output/'private-all-188-labeled-comparison.csv',index_label='request_id')
    balance_rows=[]
    for arm,score in scores.items():
        for course,values in score['balance']['per_course'].items():
            balance_rows.append(dict(model=arm,course=course,**values))
    pd.DataFrame(balance_rows).to_csv(output/'course-room-balance.csv',index=False)
    result=dict(status='EXPERIMENT COMPLETED; NO MODEL PROMOTED',
        configurations={SELECTED_ID:'Your selected 11-input model',MODEL_ID:'Revised 20-input model: 11 existing + 7 revised inputs (18 inputs)'},
        cohort=dict(training_requests=930,training_students=470,fall_requests=188,fall_students=145),
        summary=scores,paired_changes=change,chronological_validation=chronological,
        feature_catalog=catalog,protocol=protocol,
        reference_label_audit=json.loads((output/'reference-label-audit.json').read_text()),
        decision='Keep the selected 11-input model selected. The experimental tradeoff needs department assessment; no superiority established.',
        limitations=[
            'Previously examined Fall requests: retrospective development comparison, not an untouched future test.',
            'Category accuracy means agreement with recorded department categories. It does not measure student benefit.',
            'Preserved reference labels include indirect and assumed-section evidence. Existing label-review flags are not resolved by this experiment; labels have not all been individually certified by staff.',
            'Competition inputs describe the whole supplied request batch before decisions; this is not an arrival-by-arrival model.',
            'Priority uses E4 status then submission time; clashes are ignored. Unresolved comparisons (unknown class or equal/missing time) have a separate input.',
            
            'Estimated openings use RESIS archive counts and used capacity overrides for the same semester, including the Fall semester being evaluated. Karen confirmed with staff that this data is available at request time; if it was recorded after decisions, Fall results are optimistic.',
            'Joker status includes requests with no valid section preference, at Karen\'s instruction. The allocator routing still treats only explicit all-section requests as jokers.',
            'Clash-free alternatives use reconstructed training timetables and the supplied Fall timetables; overlaps with the requested course itself are ignored.',
            'Allocation retains the same conditional retrospective capacity reconstruction and recorded allowance policy in both arms.',
            'Access optimization precedes priority. Priority features are not solver winners and cannot guarantee capacity-feasible predictions.',
            'New-section predictions count requests, not sections opened. Prerequisites remain off; clashes advisory.',
            'Only alternatives and jokers reach the section allocator; regular requested recommendations reserve seats first.',
            'No semester field or semester-priority flag is added as a tree input. Competition is scoped within each term.',
            'No selected-model replacement, website change, registration, commit or push.'])
    dump(output/'course-aware-review.json',result)
    (output/'CAP-SIS-revised-20-input-model.html').write_text(render(result),encoding='utf-8')
    return result


def render(result):
    esc=lambda x:html.escape(str(x))
    def table(headers,rows):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'
    rows=[]
    for arm,name in result['configurations'].items():
        s=result['summary'][arm]
        rows.append([name,f"{s['category_metrics']['correct']}/188 ({s['category_metrics']['accuracy']:.1%})",
            s['course_suggestions'],s['requested_section_suggestions'],s['requests_without_suggestion'],
            s['staff_reviews'],f"{s['balance']['physical_room_gap']*100:.2f}",s['requested_capacity_reviews'],
            s['students_with_combined_new_proposal_overlaps']])
    change=result['paired_changes']
    features=[[x['label'],x['input'],x['role'],x['source'],x['unknown'],x['training_missing'],x['fall_missing'],
               'Yes' if x.get('used_in_fitted_tree') else 'No'] for x in result['feature_catalog']]
    validation=[]
    for fold in result['chronological_validation']:
        for arm,score in fold['models'].items():
            validation.append([fold['validation_term'],result['configurations'][arm],fold['training_requests_after_student_purge'],
                fold['validation_requests'],f"{score['accuracy']:.1%}"])
    a,b=result['summary'][SELECTED_ID],result['summary'][MODEL_ID]
    conclusion=(f"Preferred matches: {a['requested_section_suggestions']} → {b['requested_section_suggestions']} "
        f"({change['requested_section_gains']} gains, {change['requested_section_losses']} losses). "
        f"Total course suggestions: {a['course_suggestions']} → {b['course_suggestions']} "
        f"({change['course_suggestion_gains']} gains, {change['course_suggestion_losses']} losses). "
        f"Capacity-related requested reviews: {a['requested_capacity_reviews']} → {b['requested_capacity_reviews']}. "
        'Assess these outcomes alongside room balance and earlier-term validation; no model is promoted automatically.')
    label_audit=result['reference_label_audit']
    conclusion+=(f" Reference-label review flags: {label_audit['training']['existing_label_review_flags']}/930 training "
        f"and {label_audit['fall']['existing_label_review_flags']}/188 Fall. "
        'These existing flags identify indirect or assumed-section evidence. Labels are preserved reference categories, '
        'not all independently staff-certified decisions. The new features do not resolve these flags.')
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS revised 20-input model</title><style>body{font:16px/1.5 system-ui;max-width:1250px;margin:30px auto;padding:0 22px;color:#20383e;background:#f7f9fa}h1,h2{color:#0b6067}.notice{background:#fff0c9;padding:18px;border-left:5px solid #bd8200}.scroll{overflow:auto}table{border-collapse:collapse;background:white;width:100%;margin:18px 0}th,td{border:1px solid #ccdadd;padding:9px;text-align:left;vertical-align:top}th{background:#e2efef}code{word-break:break-word}</style><h1>CAP-SIS: revised 20-input model</h1><p class="notice"><strong>EXPERIMENT ONLY — selected model unchanged.</strong> Same 930 training requests, same 188 Fall requests, same department rules and tree-extension allocator. No model promoted, committed or pushed.</p><h2>What changed</h2><p>The revised model has your existing 11 inputs plus 7 revised capacity/competition inputs (features 4 and 8 removed), 18 inputs in total. The depth-five, minimum-leaf-five recipe and 0.70 new-section threshold are fixed. There is no Fall tuning. Recorded department categories remain the training labels; allocator placements are never used as feature values or replacement labels.</p><h2>Same 188-request full-system comparison</h2>'''+table(['Configuration','Category agreement','Course suggestions','Preferred matches','Without suggestion','Review flags','Room gap (points; lower better)','Requested-capacity reviews','Students with new-proposal overlaps'],rows)+'<p class="notice">'+esc(conclusion)+'''</p><p>Review flags can also accompany a suggestion. They must not be added to the number without suggestions. Room balance uses the same 20 complete physical courses, counting EECE 503P / 798S once. Suggestions are not registrations.</p><h2>Individual gains and losses</h2>'''+table(['Measure','Requests'],[[k.replace('_',' '),v] for k,v in change.items()])+'''<h2>Earlier-term validation</h2><p>Each validation term uses only earlier terms for fitting, with overlapping students removed from training. Both feature sets use the same fixed recipe. Request-batch counts use form information, never the validation outcomes.</p>'''+table(['Validation term','Configuration','Training requests after student purge','Validation requests','Category agreement'],validation)+'''<h2>Every input is labeled</h2><p>Missing counts are out of 930 training and 188 Fall requests. A feature offered to the tree may not be selected for a split. Warnings are not certified eligibility, and higher-priority counts are lower bounds with unresolved competition separately labeled.</p>'''+table(['Plain-language label','Input identifier','Status','Source / meaning','Unknown handling','Training missing','Fall missing','Used by experimental tree?'],features)+'''<h2>Limits and decisions</h2><p>'''+esc(result['decision'])+'</p><ul>'+''.join('<li>'+esc(x)+'</li>' for x in result['limitations'])+'</ul></html>'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True);p.add_argument('--updated-inputs',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();run=args.run.resolve();updated=args.updated_inputs.resolve();output=args.output.resolve()
    if not output.is_relative_to(ROOT/'local-output'):
        raise ValueError('Generated student-level experiment must stay in ignored local-output')
    output.mkdir(parents=True,exist_ok=False)
    protected=[p for folder in ['last-and-final-system','last_final_data'] for p in (ROOT/folder).rglob('*')
               if p.is_file() and '__pycache__' not in p.parts]
    protected.extend(DEFAULT_MODELS.glob('*'))
    before={str(p.relative_to(ROOT)):digest(p) for p in protected if p.is_file()}
    tables,inputs,catalog,openings,audits,notes=prepare(run,updated,output)
    columns_by_arm={SELECTED_ID:selection()['inputs'],MODEL_ID:inputs}
    temporal=chronology(tables['training'],columns_by_arm)
    fitted=fit(tables['training'],inputs)
    artifact=output/'revised-20-input-model.joblib';joblib.dump(fitted,artifact)
    encoded=fitted['encoder'].transform(tables['training'][inputs])
    used={encoded.columns[n].split('=',1)[0] for n in fitted['tree'].tree_.feature if n>=0}
    for item in catalog:item['used_in_fitted_tree']=item['input'] in used
    dump(output/'feature-catalog.json',catalog)
    nodes,rules=labeled_tree(fitted,list(encoded.columns))
    dump(output/'experimental-tree-labeled-nodes.json',nodes)
    (output/'experimental-tree-rules.txt').write_text(rules,encoding='utf-8')
    protocol=dict(role='EXPERIMENT ONLY',recipe=selection()['recipe'],
        selected_model_sha256=selection()['baseline_model_sha256'],experimental_model_sha256=digest(artifact),
        selected_inputs=selection()['inputs'],experimental_inputs=inputs,
        labels='Unchanged recorded department categories; never allocator-generated pseudo-labels.',
        training_uses_fall=False,fall_used_for_tuning=False,feature_builder_calls_optimizer=False,
        raw_semester_added_as_feature=False,selected_model_promoted=False,committed=False,pushed=False)
    protocol['experimental_code_sha256']={str(p.relative_to(ROOT)):digest(p) for p in
        [Path(__file__),Path(__file__).with_name('input_20_features.py'),Path(__file__).with_name('request_notes.py')]}
    signatures={SELECTED_ID:replay(run,updated,output/SELECTED_ID)}
    signatures[MODEL_ID]=replay(run,updated,output/MODEL_ID,extra=tables['fall'][EXTRA_INPUTS],
        model=fitted,artifact=artifact,inputs=inputs)
    if len(set(signatures.values()))!=1:raise ValueError('System evidence changed between control and experiment')
    protocol['common_allocation_evidence_sha256']=signatures[SELECTED_ID]
    if any(digest(ROOT/name)!=expected for name,expected in before.items()):
        raise ValueError('Core code, raw data or selected artifact changed during experiment')
    protocol['unchanged_protected_files_verified']=len(before)
    dump(output/'protected-source-fingerprints.json',before)
    dump(output/'protocol.json',protocol)
    result=evaluate(output,run,temporal,catalog,protocol)
    print(json.dumps({arm:dict(category_correct=s['category_metrics']['correct'],suggestions=s['course_suggestions'],
        preferred=s['requested_section_suggestions'],reviews=s['staff_reviews'],room_gap_points=s['balance']['physical_room_gap']*100)
        for arm,s in result['summary'].items()},indent=2))


if __name__=='__main__':main()

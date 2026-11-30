"""Readable local comparison of four retrospective systems on an identical cohort."""

import _paths  # Resolve the independent system without moving its files.
import argparse
import hashlib
import html
import json
from pathlib import Path
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, confusion_matrix
from category_evaluation import REQUEST_TIME_CONFIRMATION, category_metrics, majority_reference
from train_from_organized import TRAINING, EXPECTED_SHA256

ROOT=_paths.ROOT
CATEGORIES=['requested section','another section','new section','rejected']


def compare(run,updated,output,original_results=None,updated_results=None):
    run,updated,output=map(Path,(run,updated,output))
    output.mkdir(parents=True,exist_ok=False)
    manifests=json.loads((updated/'manifest.json').read_text(encoding='utf-8'))
    original_results=Path(original_results) if original_results else run/'last_final'
    updated_results=Path(updated_results) if updated_results else updated/'results'
    original_report=json.loads((original_results/'fall_final_system_replay.json').read_text())
    updated_report=json.loads((updated_results/'fall_final_system_replay.json').read_text())
    from replay_capacity import CAPACITY_BASIS
    from prepare_fall_tree_inputs import digest
    for folder,report in ((original_results,original_report),(updated_results,updated_report)):
        if report.get('capacity_basis')!=CAPACITY_BASIS:
            raise ValueError('Old capacity population is superseded; rerun into a new results directory')
        reconciliation=report['capacity_reconciliation']
        if digest(folder/'capacity_snapshot.csv')!=reconciliation['snapshot_sha256']:
            raise ValueError('Capacity snapshot changed')
        if digest(folder/'room_resource_inventory.json')!=reconciliation['room_inventory_sha256']:
            raise ValueError('Room inventory changed')
    if original_report['capacity_reconciliation']['snapshot_sha256']!=updated_report['capacity_reconciliation']['snapshot_sha256']:
        raise ValueError('All configurations must use the same capacity population')
    training_metadata={v:json.loads((folder/'training_metadata.json').read_text())
        for v,folder in [('original',run/'models'),('updated',updated/'models')]}
    tables={}
    for version,folder in [('original',original_results),('updated',updated_results)]:
        for n in ('34','11'):
            table=pd.read_csv(folder/f'fall_{n}_system_results.csv',dtype=str,keep_default_na=False).set_index('request_id')
            if len(table)!=188 or not table.index.is_unique:raise ValueError('Incorrect evaluation cohort')
            tables[f'{version}-{n}']=table
    baseline=tables['original-34']
    for table in tables.values():
        if not baseline.index.equals(table.index) or not baseline[['student','course','recorded_tree_label','recorded_placed_crn']].equals(table[['student','course','recorded_tree_label','recorded_placed_crn']]):
            raise ValueError('Comparisons require identical ordered requests, identities and labels')
    if hashlib.sha256(TRAINING.read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=EXPECTED_SHA256:
        raise ValueError('Approved training labels changed')
    reference=majority_reference(pd.read_csv(TRAINING).decision,baseline.recorded_tree_label)
    section=pd.read_csv(ROOT/'last_final_data/allocator data.csv',dtype=str,keep_default_na=False)
    frame=pd.read_pickle(run/'features/fall_option_frame.pkl')
    candidate_crns=set(frame.loc[~frame.is_new_section_option.astype(bool),'option_id'])
    section=section[section.term_code.eq('202710') & section.crn.isin(candidate_crns)].set_index('crn')
    capacity=pd.read_csv(original_results/'capacity_snapshot.csv',dtype=str,keep_default_na=False).set_index('crn')
    section['start']=pd.to_numeric(capacity.protected_background.reindex(section.index),errors='coerce')
    section['limit']=pd.to_numeric(section.published_capacity_used,errors='coerce')
    valid=section.start.ge(0)&section.limit.gt(0)&capacity.status.reindex(section.index).eq('usable_conditional_reconstruction')
    scope=section[valid].copy()
    checks=json.loads((updated/'fall_checks.json').read_text())
    clash={}
    for row in checks:
        rule=next(r for r in row['rules'] if r['rule']=='R5')
        clash[(row['request_id'],row['option_id'])]='known clash' if rule['violated'] else 'no observed clash' if rule['status']=='PASS' else 'unknown'
    summary={};balance=scope[['course','start','limit']].copy()
    def spread(load):
        rates=load/scope.limit
        return float((rates.groupby(scope.course).max()-rates.groupby(scope.course).min())[scope.groupby('course').size().ge(2)].mean())
    baseline_spread=spread(scope.start)
    for key,table in tables.items():
        proposed=table[table.proposed_crn.ne('')]
        additions=proposed.proposed_crn.value_counts().reindex(scope.index,fill_value=0)
        # The allocator conservatively does not spend seats from a proposed
        # switch until its release is confirmed. Match that same population.
        planned=scope.start+additions
        if planned.lt(0).any():raise ValueError('Switch releases imply a negative projected section load')
        balance[key]=planned
        stats=(original_report if key.startswith('original') else updated_report)['models'][key.rsplit('-',1)[1]]
        states=pd.Series([clash.get((rid,row.proposed_crn),'unknown') for rid,row in proposed.iterrows()],dtype=object).value_counts().to_dict()
        summary[key]=dict(requests=len(table),tree_correct=int(table.tree_prediction.eq(table.recorded_tree_label).sum()),
            tree_accuracy=float(accuracy_score(table.recorded_tree_label,table.tree_prediction)),
            balanced_accuracy=float(balanced_accuracy_score(table.recorded_tree_label,table.tree_prediction)),
            macro_f1=float(f1_score(table.recorded_tree_label,table.tree_prediction,labels=CATEGORIES,average='macro',zero_division=0)),
            confusion_matrix=confusion_matrix(table.recorded_tree_label,table.tree_prediction,labels=CATEGORIES).tolist(),
            category_metrics=category_metrics(table.recorded_tree_label,table.tree_prediction),
            proposed_sections=len(proposed),staff_review=int(table.staff_review.ne('').sum()),
            section_matches_recorded=int((proposed.proposed_crn==proposed.recorded_placed_crn).sum()),
            proposed_section_switches=int(proposed.switch_from_crn.ne('').sum()),proposal_clash_evidence=states,
            estimated_occupancy_rate=float(planned.sum()/scope.limit.sum()),
            mean_course_occupancy_spread=spread(planned),baseline_mean_course_occupancy_spread=baseline_spread,
            estimated_seats_above_published_limits=int((planned-scope.limit).clip(lower=0).sum()),
            review_reasons=stats['review_reasons'],optimizer_optimal=stats['optimizer']['optimal'],
            new_section_demand=table[table.tree_prediction.eq('new section')].course.value_counts().to_dict())
        version,n=key.rsplit('-',1)
        fitted=training_metadata[version]['models'][n]
        summary[key]['tree_depth']=fitted['depth']
        summary[key]['grouped_development_accuracy']=fitted['grouped_validation_accuracy_by_depth'][str(fitted['depth'])]
        scenario=stats['historical_expansion_scenario']
        summary[key]['historical_expansion_scenario']=dict(proposals=scenario['proposals'],
            additional_seats_by_section=scenario['added_seats'],all_require_staff_review=True,
            crn_changes_from_main=int(table.proposed_crn.ne(table.historical_expansion_scenario_crn).sum()))
    changes={}
    for n in ('34','11'):
        a,b=tables[f'original-{n}'],tables[f'updated-{n}']
        changes[n]=dict(tree_categories_changed=int(a.tree_prediction.ne(b.tree_prediction).sum()),
            section_proposals_changed=int(a.proposed_crn.ne(b.proposed_crn).sum()),
            staff_review_status_changed=int(a.staff_review.ne('').ne(b.staff_review.ne('')).sum()),
            staff_review_explanation_changed=int(a.staff_review.ne(b.staff_review).sum()))
    metadata=dict(configurations=summary,category_reference=reference,
        request_time_confirmation=REQUEST_TIME_CONFIRMATION,changes=changes,capacity_basis=CAPACITY_BASIS,
        capacity_reconciliation=original_report['capacity_reconciliation'],matching=manifests['matching'],
        unresolved_source_identities=manifests['unresolved_source_identities'],
        feature_changes=dict(training=manifests['training_changes'],fall=manifests['fall_changes']),
        balance_scope=dict(sections=len(scope),candidate_sections=len(candidate_crns),missing_inventory_sections=len(candidate_crns-set(section.index)),excluded_unknown_or_negative=int((~valid).sum()),
            baseline_occupancy_rate=float(scope.start.sum()/scope.limit.sum()),baseline_spread=baseline_spread),
        warnings=['Retrospective comparison: Fall was previously inspected; these are not untouched test results.',
          'Recorded decision agreement does not establish recommendation quality or department acceptance.',
          'Staff confirmed request-time availability of the supplied data. Existing missing timetable entries remain unknown.',
          'Two training source identities remain unresolved; all 930 training requests are retained without guessed identities.',
          'Published limits differ from physical room limits. No student registered and no seat/section opened.',
          'Historical recorded placements are used for capacity-background reconstruction and evaluation; historical expansion scenarios still require staff approval.',
          'Capacity now protects noncohort seats by subtracting only selected recorded placements from archived enrollment. Their inclusion in the archive is an unverified retrospective assumption. Original negative estimates remain flagged.',
          'Balance uses that corrected common background plus proposals. Proposed switch releases are not spent before confirmation. Earlier capacity projections are superseded.',
          'Clash-free counts concern observed clashes and hard failures; restriction/seat warnings do not certify eligibility.',
          'Original static curriculum features were retained as approved; prerequisite checking stayed off.',
          'The branch allocator retains its existing Fall E4 priority in addition to Spring E4 priority; this inherited policy was not changed in this input experiment.'])
    provenance={}
    fields=json.loads((ROOT/'model/released/selected_tree.json').read_text())['input_columns']
    form={'major','error_type','class_level','has_petition','n_submissions','submit_rank','requests_this_term','is_lab','course_level'}
    catalogue={c for c in fields if c.startswith('rule_')} | {'coreq_pair_requested'}
    observed={'student_registered_sections','n_clash_free_options','asked_clash_minutes','asked_n_clash_free_alternatives'}
    reconstructed={'asked_free_seats_at_open','asked_room_seats_left_at_open','asked_fill_at_open','asked_section_registered_requesters','course_unmet_room'}
    for field in fields:
        if field in form:
            source='Request form, submission log or course code at form close. Missing answers and staff-entered times need explicit handling.'
        elif field in catalogue:
            source='Applicable catalogue/study plan and form answers. Original contextual feature retained; no completed-course prerequisite check is performed.'
        elif field in observed:
            source='Staff-confirmed request-time registrations and section meeting times. Existing missing entries and incomplete schedules remain unknown.'
        elif field in reconstructed:
            source='Occupancy/registrations and room inventory: staff confirmed supplied data is available at request time. The capacity replay retains its documented background reconstruction and conservation checks.'
        elif field=='student_overrides_before':
            source='Override log demonstrably available before the request, plus a known submission time. Later approval is not prospective evidence.'
        elif field in {'asked_room_slack'}:
            source='Published section limits and every physical/shared room constraint in the applicable term. Room size does not authorize section expansion.'
        else:
            source='Applicable listed-section inventory, published limits, meeting times and/or submission-time course/section demand; request-time availability was confirmed with staff. Missing entries remain unknown.'
        provenance[field]=source
    metadata['live_input_requirements']=provenance
    (output/'comparison.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    def esc(x):return html.escape(str(x))
    rows=''
    category_rows=''
    for key,s in summary.items():
        rows+=f'<tr><th>{esc(key)}</th><td>{s["tree_correct"]}/188</td><td>{s["macro_f1"]:.3f}</td><td>{s["proposed_sections"]}</td><td>{s["staff_review"]}</td><td>{s["section_matches_recorded"]}</td><td>{s["estimated_occupancy_rate"]:.1%}</td><td>{s["mean_course_occupancy_spread"]:.1%}</td></tr>'
    for key,s in [(k,v['category_metrics']) for k,v in summary.items()]+[('Training-majority reference',reference['evaluation'])]:
        for label,c in s['per_category'].items():
            category_rows+=f'<tr><th>{esc(key)}</th><td>{esc(label)}</td><td>{c["actual"]}</td><td>{c["predicted"]}</td><td>{c["correct"]}</td><td>{c["precision"]:.1%}</td><td>{c["recall"]:.1%}</td><td>{c["f1"]:.3f}</td></tr>'
    details=''
    for rid,row in baseline.iterrows():
        values=[tables[k].loc[rid] for k in tables]
        differs=len({(v.tree_prediction,v.proposed_crn,v.staff_review) for v in values})>1
        details+=f'<tr data-diff="{str(differs).lower()}"><th>{esc(rid)}<br>{esc(row.course)}<br><small>{esc(row.student)}</small></th><td>{esc(row.recorded_tree_label)}<br>{esc(row.recorded_placed_crn)}</td>'
        for v in values:
            details+=f'<td><b>{esc(v.tree_prediction)}</b><br>CRN: {esc(v.proposed_crn or "—")}<br>{esc(v.staff_review)}'+(f'<br>Clash evidence: {esc(clash.get((rid,v.proposed_crn),"unknown"))}' if v.proposed_crn else '')+(f'<br>Switch from {esc(v.switch_from_crn)}' if v.switch_from_crn else '')+(f'<br><small>Historical expansion scenario: {esc(v.historical_expansion_scenario_crn)}; staff approval required</small>' if v.historical_expansion_scenario_crn and v.historical_expansion_scenario_crn!=v.proposed_crn else '')+'</td>'
        details+='</tr>'
    balance_rows=''.join('<tr><th>'+esc(crn)+'</th>'+''.join(f'<td>{esc(v)}</td>' for v in row)+'</tr>' for crn,row in balance.iterrows())
    notes=''.join(f'<li>{esc(w)}</li>' for w in metadata['warnings'])
    provenance_rows=''.join(f'<tr><th>{esc(name)}</th><td>{esc(source)}</td></tr>' for name,source in provenance.items())
    validation_rows=''.join(f'<tr><th>{esc(key)}</th><td>{s["tree_depth"]}</td><td>{s["grouped_development_accuracy"]:.1%}</td><td>{s["balanced_accuracy"]:.1%}</td></tr>' for key,s in summary.items())
    scenario_rows=''.join(f'<tr><th>{esc(key)}</th><td>{s["historical_expansion_scenario"]["proposals"]}</td><td>{s["historical_expansion_scenario"]["crn_changes_from_main"]}</td><td>{esc(json.dumps(s["historical_expansion_scenario"]["additional_seats_by_section"]))}</td></tr>' for key,s in summary.items())
    result=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CAP-SIS input comparison</title>
    <style>body{{font:16px system-ui,sans-serif;color:#183238;background:#f7f9f9;margin:32px auto;max-width:1500px;padding:0 24px}}h1,h2{{color:#075b60}}table{{border-collapse:collapse;background:white;width:100%;margin:18px 0}}th,td{{text-align:left;padding:12px;border:1px solid #d7e1e2;vertical-align:top}}thead{{background:#e4f1f0}}small{{color:#546c71}}input,select{{font:inherit;padding:10px;margin:8px}}.scroll{{overflow:auto}}.note{{padding:16px;background:#fff3d9}}button{{padding:8px}}@media print{{input,select{{display:none}}body{{margin:0}}}}</style>
    <h1>CAP-SIS: original and updated inputs</h1><p>Same 930 training requests and 188 Fall requests in four independently trained configurations. {esc(REQUEST_TIME_CONFIRMATION)}</p>
    <p class="note">Capacity accounting corrected: noncohort seats are now retained. This conditional retrospective replay assumes recorded selected placements are included in the archive; timing remains unverified. Earlier capacity projections are superseded. Two training identities remain unresolved. This report contains pseudonymous student-level results and should remain private.</p>
    <h2>System comparison</h2><p>Category agreement and specific section agreement are historical comparisons, not a judgment that a proposal is correct. Occupancy and balance are estimates over {len(scope)} comparable candidate sections. Lower spread means closer occupancy rates within each course; differences also reflect how many requests receive proposals.</p>
    <div class="scroll"><table><thead><tr><th>Configuration</th><th>Category matches</th><th>Macro F1</th><th>Section proposals</th><th>Staff reviews</th><th>Section matches</th><th>Est. occupancy</th><th>Mean course spread</th></tr></thead><tbody>{rows}</tbody></table></div>
    <h2>Simple category reference and per-category performance</h2><p>The training-majority reference always predicts <b>{esc(reference['category'])}</b>, selected from the approved training labels only. On Fall it matches <b>{reference['evaluation']['correct']}/188 ({reference['evaluation']['accuracy']:.1%})</b>, with balanced accuracy {reference['evaluation']['balanced_accuracy']:.1%} and macro F1 {reference['evaluation']['macro_f1']:.3f}. This reference does not allocate sections, approve requests or measure room balance.</p><p>Recall measures how many recorded cases were recognized; precision measures how many predictions match the recorded category. Undefined precision is reported as zero.</p><div class="scroll"><table><thead><tr><th>Configuration</th><th>Category</th><th>Recorded cases</th><th>Predicted cases</th><th>Correct</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead><tbody>{category_rows}</tbody></table></div>
    <details><summary>Tree development and category balance</summary><p>Depth was selected with the same student-grouped training folds for all configurations, before Fall scoring. Development accuracy is the selected-depth cross-validation score; balanced accuracy gives each Fall category equal weight.</p><table><thead><tr><th>Configuration</th><th>Selected depth</th><th>Grouped development accuracy</th><th>Fall balanced accuracy</th></tr></thead><tbody>{validation_rows}</tbody></table></details>
    <h2>Effect of updating inputs</h2><pre>{esc(json.dumps(changes,indent=2))}</pre><p>Changed training inputs: {esc(manifests['training_changes'])}. Changed Fall inputs: {esc(manifests['fall_changes'])}.</p>
    <details><summary>Historical capacity-increase scenario</summary><p>The main comparison above uses the branch's ordinary proposal output. The separate scenario uses the same recorded, section-specific historical increase bounds and all room constraints. Staff approval is required; these later records do not establish future authorization. The projected balance table below describes the main proposals.</p><table><thead><tr><th>Configuration</th><th>Scenario proposals</th><th>CRNs differing from main</th><th>Supported extra-seat bounds by section resource</th></tr></thead><tbody>{scenario_rows}</tbody></table></details>
    <h2>Unresolved evidence and interpretation</h2><ul>{notes}</ul><p>Unresolved training requests: {esc(', '.join(manifests['unresolved_source_identities']))}. The identity audit does not infer that other missing schedules are clash-free.</p>
    <details><summary>What all 34 inputs require in a live system</summary><p>This maps inputs to required sources. Request-time availability was confirmed with staff; missing values remain unknown. The experiment changes only the three stated clash comparisons.</p><table><thead><tr><th>Approved input</th><th>Required live evidence and historical limits</th></tr></thead><tbody>{provenance_rows}</tbody></table></details>
    <h2>Request-by-request proposals</h2><p>Each cell shows the tree category, actual proposed CRN where available, and the staff-review explanation.</p><input id="search" aria-label="Search requests" placeholder="Search request, course, CRN or reason"><select id="mode" aria-label="Filter requests"><option value="all">All 188 requests</option><option value="changed">Different between configurations</option></select><span id="count"></span>
    <div class="scroll"><table id="requests"><thead><tr><th>Request / course</th><th>Recorded decision / CRN</th><th>Original 34</th><th>Original 11</th><th>Updated 34</th><th>Updated 11</th></tr></thead><tbody>{details}</tbody></table></div>
    <details><summary>Section balance and projected loads</summary><p>Start is archived enrollment minus only the selected cohort's recorded seats. Other students remain counted. Proposed outgoing switches do not create available seats before confirmation. None of these changes has been executed.</p><div class="scroll"><table><thead><tr><th>CRN</th>{''.join('<th>'+esc(c)+'</th>' for c in balance.columns)}</tr></thead><tbody>{balance_rows}</tbody></table></div></details>
    <script>function filter(){{let q=document.getElementById('search').value.toLowerCase(),m=document.getElementById('mode').value,n=0;document.querySelectorAll('#requests tbody tr').forEach(r=>{{let show=r.textContent.toLowerCase().includes(q)&&(m==='all'||r.dataset.diff==='true');r.hidden=!show;if(show)n++}});document.getElementById('count').textContent=n+' requests shown'}}document.getElementById('search').oninput=filter;document.getElementById('mode').onchange=filter;filter();</script></html>'''
    (output/'CAP-SIS-comparison.html').write_text(result,encoding='utf-8')
    print(json.dumps(dict(configurations=summary,changes=changes,balance_scope=metadata['balance_scope']),indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--updated-inputs',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--original-results',type=Path)
    p.add_argument('--updated-results',type=Path)
    a=p.parse_args();compare(a.run,a.updated_inputs,a.output,a.original_results,a.updated_results)

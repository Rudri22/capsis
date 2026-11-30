"""Same-cohort rerun after the department's three allocator regressions.

Aggregate publication is separate from private request-level review evidence.
The approved models and the pre-fix replay remain frozen.
"""
import _paths
import argparse
import hashlib
import html
import json
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from evaluate_depth_comparison import read, preferences, score_plan, transitions
from proposal_timetables import load_versions, prepare, report as timetable_report
from publish_aggregate_analysis import assert_aggregate
from train_from_organized import ROOT


def audit_saved(table,versions):
    requests=[dict(request_id=rid,student=row.student,term_code='202710') for rid,row in table.iterrows()]
    options=[dict(request_id=rid,crn=row.proposed_crn,
                  proposal_meeting_versions=versions.get(row.proposed_crn,[None]))
             for rid,row in table.iterrows() if row.proposed_crn]
    return timetable_report(options,prepare(SimpleNamespace(),requests,options))


def counts(audit):
    return dict(checked_pairs=audit['checked_proposal_pairs'],
        students_with_overlaps=audit['students_with_overlaps'],
        affected_requests=len(audit['requests_with_overlaps']),
        overlap_pairs=len(audit['overlap_pairs']),
        students_with_unknown_pairs=audit['students_with_unknown_pairs'],
        unknown_pairs=len(audit['unknown_pairs']))


def evaluate(study,run,baseline,output):
    study,run,baseline,output=(Path(p).resolve() for p in (study,run,baseline,output))
    output.mkdir(parents=True,exist_ok=False)
    protocol=json.loads((study/'protocol.json').read_text())
    for name,expected in protocol['unchanged_sha256'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('A frozen source, pinned engine, model or baseline changed: '+name)
    sections=read(ROOT/'last_final_data/allocator data.csv')
    sections=sections[sections.term_code.eq('202710')].set_index('crn')
    reference=read(baseline/'updated/fall_34_system_results.csv').set_index('request_id')
    requests=read(run/'sources/clean/requests.csv').set_index('request_id').loc[reference.index]
    corrections=set(read(ROOT/'last_final_data/other data/request corrections.csv').request_id)
    choices=preferences(requests,sections,corrections)
    snapshot=read(baseline/'updated/capacity_snapshot.csv').set_index('crn')
    rooms=json.loads((baseline/'updated/room_resource_inventory.json').read_text())
    no_fixed=read(ROOT/'last-and-final-system/fall_no_fixed_meetings.csv')
    confirmed={(r.term_code,r.course,r.crn) for r in no_fixed.itertuples()
               if r.meeting_mode=='online_no_fixed_meeting' and r.evidence=='user_confirmed'}
    versions=load_versions(run/'sources/clean',run/'sources/resis','202710',confirmed)
    summary={};tables={};audits={};cases=[];changes={}
    source_fields=['student','course','requested_crn','recorded_tree_label','recorded_placed_crn','recorded_outcome','tree_prediction']
    for version in ('original','updated'):
        old_report=json.loads((baseline/version/'fall_final_system_replay.json').read_text())
        new_report=json.loads((study/version/'fall_final_system_replay.json').read_text())
        if old_report['capacity_reconciliation']!=new_report['capacity_reconciliation']:
            raise ValueError('Resource population or source evidence changed')
        for filename in ('capacity_snapshot.csv','room_resource_inventory.json'):
            if (baseline/version/filename).read_bytes()!=(study/version/filename).read_bytes():
                raise ValueError('Capacity inventory differs')
        for n in ('34','11'):
            configuration=f'{version}-{n}'
            for phase,base in [('before',baseline),('after',study)]:
                folder=base/version;path=folder/f'fall_{n}_system_results.csv'
                table=read(path).set_index('request_id')
                if len(table)!=188 or not table.index.equals(reference.index) or table.student.nunique()!=145:
                    raise ValueError('Cohort changed')
                if not table[source_fields].equals(reference[source_fields].assign(tree_prediction=table.tree_prediction)):
                    raise ValueError('Evaluation source facts differ')
                audit=json.loads((folder/f'capacity_audit_{n}.json').read_text())
                if not all(audit[p]['checked'] and audit[p]['additional_room_capacity_violations']==0
                           for p in ('main','historical_expansion_scenario')):
                    raise ValueError('Recorded room constraint check failed')
                combined=audit_saved(table,versions)
                key=f'{phase}/{configuration}'
                entry=score_plan(table,choices,sections,snapshot,rooms)
                entry.update(combined_timetable=counts(combined),
                    requests_without_suggestion=int(table.proposed_crn.eq('').sum()),
                    suggestions_requiring_staff_review=int((table.proposed_crn.ne('')&table.staff_review.ne('')).sum()),
                    added_modeled_room_violations=0,
                    optimizer=(old_report if phase=='before' else new_report)['models'][n]['optimizer'])
                if phase=='after':
                    saved=json.loads((folder/f'combined_timetable_{n}.json').read_text())
                    if counts(saved['main'])!=counts(combined):
                        raise ValueError('Saved combined timetable differs from the recomputed audit')
                    marked=set(table.index[table.combined_proposal_clash.eq('True')])
                    if marked!=set(combined['requests_with_overlaps']):
                        raise ValueError('A combined timetable overlap was not surfaced on its request')
                    if any(not table.loc[rid,'staff_review'] for rid in combined['requests_with_overlaps']+combined['requests_with_unknown_pairs']):
                        raise ValueError('A timetable issue is missing staff review')
                    entry['historical_expansion_combined_timetable']=counts(saved['historical_expansion_scenario'])
                    entry['advisory_clash_priority']=new_report['models'][n]['advisory_clash_priority']
                summary[key],tables[key],audits[key]=entry,table,combined
            before,after=tables['before/'+configuration],tables['after/'+configuration]
            if not before[source_fields].equals(after[source_fields]):
                raise ValueError('A frozen model prediction or source fact changed')
            changes[configuration]=transitions(before,after,choices)
            changes[configuration]['model_predictions_changed']=0
            for rid,row in after.iterrows():
                old=before.loc[rid]
                if (old.proposed_crn,old.staff_review)!=(row.proposed_crn,row.staff_review):
                    cases.append(dict(configuration=configuration,request_id=rid,course=row.course,
                        before_suggestion=old.proposed_crn,after_suggestion=row.proposed_crn,
                        before_preferred=old.proposed_crn in choices[rid],after_preferred=row.proposed_crn in choices[rid],
                        before_review=old.staff_review,after_review=row.staff_review,
                        combined_overlap=rid in audits['after/'+configuration]['requests_with_overlaps'],
                        combined_timing_unknown=rid in audits['after/'+configuration]['requests_with_unknown_pairs'],
                        reviewer_assessment='',reviewer_reason=''))
    department=reference.copy()
    department['proposed_crn']=department.recorded_placed_crn.where(department.recorded_outcome.str.startswith('placed'),'')
    summary['department']=score_plan(department,choices,sections,snapshot,rooms,department=True)
    result=dict(summary=summary,changes=changes,
        base_commit=protocol['base_commit'],same_cohort_and_models=True,pinned_pr53_unchanged=True,
        source_data_unchanged=True,physical_balance_courses=21,
        review_status='Department review pending. Approved model defaults remain unchanged; no model selected.',
        review_source='https://github.com/Rudri22/capsis/commit/22f67fb34e7899616e530cd0e52e094c709cda51#commitcomment-212420576',
        fixes=[
            'Compare new proposals for the same known student; preserve all meeting versions and surface uncertain comparisons.',
            'Clashes remain advisory. Retain maximum access and academic priority, minimize the number of affected requests before submission order, and count an already-clashing request once. The pinned PR53 engine is unchanged.',
            'Determine sole feasibility using checked options and actual section/room availability before applying primary candidate priority.',
            'Check a held requested CRN regardless of predicted category, deriving the flag from the supplied registration evidence when available.'],
        notes=[
            'Course access, room balance and requested-section fulfillment are separate measures. All model placements remain suggestions.',
            'Staff-review counts may include suggested requests with advisory overlaps or unknown pair timing; they are no longer simply the complement of suggestion counts.',
            'Known combined overlaps are those observed in every available pair of source versions. Missing/disagreeing evidence remains unknown and is surfaced separately.',
            'The room mean uses the same 21 usable multi-section courses before and after. EECE 380 and EECE 435L remain excluded from that mean because of flagged additional archived sections; all their requests remain in access and preference counts.',
            'All main and historical-expansion plans passed recorded room constraints. No outgoing switch releases were spent before confirmation.',
            'Staff-confirmed request-time availability is accepted. Fall was already inspected; this remains a retrospective comparison on the documented capacity reconstruction.',
            'Model selection and live-use assessment remain on hold for department review of this rerun.'])
    assert_aggregate(result)
    (output/'allocator-review-summary.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
    pd.DataFrame(cases).to_csv(output/'allocator-review-cases.csv',index=False)
    (output/'private-timetable-audits.json').write_text(json.dumps(audits,indent=2),encoding='utf-8',newline='\n')
    text=markdown(result)
    (output/'ALLOCATOR_REVIEW.md').write_text(text,encoding='utf-8',newline='\n')
    (output/'CAP-SIS-allocator-review.html').write_text(render(result,text),encoding='utf-8',newline='\n')
    print(text)
    return result


def markdown(result):
    lines=['# Allocator fixes and same cohort rerun','',
        'This rerun addresses the three blockers from the department review of commit `22f67fb`. '
        'The four approved model artifacts, training inputs, 188 Fall requests and resource population are frozen. '
        'No model is retrained or selected. Department assessment of the corrected allocator remains pending.','',
        '## Course access then room balance then requested sections','',
        '| Configuration | Course suggestions | Room gap in points | Requested-section suggestions | Students with all requests suggested | Staff reviews | Suggested requests also needing review | Students with new-proposal overlaps | Students with unknown pair timing |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for phase in ('before','after'):
        for version in ('original','updated'):
            for n in ('34','11'):
                key=f'{phase}/{version}-{n}';v=result['summary'][key];c=v['combined_timetable']
                lines.append(f'| {key} | {v["course_suggestions"]} | {v["balance"]["physical_room_gap"]*100:.2f} | {v["requested_section_suggestions"]} | {v["students_with_all_selected_requests_suggested"]} | {v["staff_reviews"]} | {v["suggestions_requiring_staff_review"]} | {c["students_with_overlaps"]} | {c["students_with_unknown_pairs"]} |')
    dept=result['summary']['department']
    lines += ['',f'Department historical reference: {dept["course_suggestions"]} recorded placements, '
        f'{dept["balance"]["physical_room_gap"]*100:.2f}-point room gap and '
        f'{dept["requested_section_suggestions"]} verifiable requested-section matches. '
        'The department figures are recorded placements, while model figures are suggestions. '
        'Preferences are verifiable for 180 of the 188 requests.','',
        'Lower room gaps are more even, over the same 21-course usable inventory. '
        'Unknown timetable comparisons are not counted as clash-free. '
        'A staff-review flag can coexist with a suggestion because clashes are advisory.','',
        '## Individual gains and losses','',
        '| Configuration | Gain course suggestion | Lose course suggestion | Gain requested section | Lose requested section | Model predictions changed |',
        '| --- | ---: | ---: | ---: | ---: | ---: |']
    for key,v in result['changes'].items():
        lines.append(f'| {key} | {v["course_suggestion_gains"]} | {v["course_suggestion_losses"]} | {v["requested_section_gains"]} | {v["requested_section_losses"]} | 0 |')
    lines += ['', '## Fixes and interpretation','']
    lines += ['- '+v for v in result['fixes']+result['notes']]
    lines += ['', 'The JSON summary includes per-course room gaps, per-category scores, solver diagnostics and '
        'main/expansion timetable counts. Detailed changed-request review sheets and timetable pairs remain '
        'in ignored local-output and are not committed.','',
        '## Reproduce locally','',
        'Use the saved original preparation/model directory, matching updated preparation/model directory '
        'and preserved pre-fix results from commit 22f67fb. Choose a new output directory. '
        'The driver fingerprints the supplied evidence, reruns the unchanged model artifacts through the '
        'corrected allocator and produces private case reviews plus an aggregate report.','',
        '```powershell',
        '.\\.venv\\Scripts\\python.exe experiments/scripts/run_allocator_review.py --run local-output/final-comparison/original --updated-inputs local-output/final-comparison/updated --baseline local-output/capacity-corrected --output local-output/allocator-review-new',
        '```','']
    return '\n'.join(lines)


def render(result,text):
    esc=html.escape
    rows=''
    keys=[f'{phase}/{version}-{n}' for phase in ('before','after')
          for version in ('original','updated') for n in ('34','11')]+['department']
    for key in keys:
        v=result['summary'][key]
        c=v.get('combined_timetable',{})
        values=[key,v['course_suggestions'],f'{v["balance"]["physical_room_gap"]*100:.2f}',
            v['requested_section_suggestions'],v['staff_reviews'],v.get('suggestions_requiring_staff_review','—'),
            c.get('students_with_overlaps','—'),c.get('students_with_unknown_pairs','—')]
        rows+='<tr>'+''.join('<td>'+esc('—' if x is None else str(x))+'</td>' for x in values)+'</tr>'
    transitions_rows=''.join('<tr>'+''.join('<td>'+esc(str(x))+'</td>' for x in
        [key,v['course_suggestion_gains'],v['course_suggestion_losses'],v['requested_section_gains'],v['requested_section_losses']])+'</tr>'
        for key,v in result['changes'].items())
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS allocator review</title><style>body{{font:16px system-ui,sans-serif;line-height:1.5;max-width:1400px;margin:32px auto;padding:0 24px;color:#20383e;background:#f6f9f9}}h1,h2{{color:#0b6067}}table{{border-collapse:collapse;width:100%;background:white;margin:18px 0}}th,td{{padding:10px;border:1px solid #ccdadd;text-align:left;vertical-align:top}}thead{{background:#e2efef}}.scroll{{overflow:auto}}.note{{background:#fff1d4;padding:16px}}</style><h1>CAP-SIS allocator fixes and rerun</h1><p class="note">Same four model artifacts and same 188 requests. No replacement selected. Department review pending. Model counts are suggestions; department counts are recorded placements.</p><h2>Course access, room balance and requested sections</h2><div class="scroll"><table><thead><tr>{''.join('<th>'+esc(x)+'</th>' for x in ['Plan','Course access','Room gap (points)','Requested section','Staff reviews','Suggested + review','Students with combined overlaps','Students with unknown comparisons'])}</tr></thead><tbody>{rows}</tbody></table></div><p>Lower room gaps are more even over the same 21 usable multi-section courses. Requested sections are verifiable for 180 requests. Unknown comparisons are not certified clash-free. A suggested request can also require staff review because clashes remain advisory.</p><h2>Individual gains and losses</h2><div class="scroll"><table><thead><tr><th>Configuration</th><th>Gain course suggestion</th><th>Lose course suggestion</th><th>Gain requested section</th><th>Lose requested section</th></tr></thead><tbody>{transitions_rows}</tbody></table></div><h2>Fixes</h2><ol>{''.join('<li>'+esc(v)+'</li>' for v in result['fixes'])}</ol><h2>Interpretation and remaining review</h2><ul>{''.join('<li>'+esc(v)+'</li>' for v in result['notes'])}</ul><p>Source data and all 188 category predictions per model are unchanged. Detailed request-level review sheets remain local. No student was registered and no section was opened by this experiment.</p></html>'''


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study',type=Path,required=True)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();evaluate(a.study,a.run,a.baseline,a.output)

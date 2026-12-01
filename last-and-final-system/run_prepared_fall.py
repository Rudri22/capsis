"""Run the approved tree -> joint optimizer comparison on 188 Fall requests.

All figures are retrospective. Unknown/negative evidence goes to staff review;
no new seats are silently authorized. No actual registrations are modified.
"""
import argparse
import hashlib
import json,sys
import re
from collections import Counter
from pathlib import Path
import joblib
import pandas as pd

parser = argparse.ArgumentParser(description="Run approved trees and the joint allocator on prepared Fall data; --schema 11 runs only the smaller tree")
parser.add_argument("--run", type=Path, required=True)
parser.add_argument("--models", type=Path, required=True)
parser.add_argument("--updated-inputs", type=Path)
parser.add_argument("--results-output", type=Path, help="New directory for results, keeping prepared data intact")
parser.add_argument('--schema', choices=('both', '11', '34', 'selected'), default='both',
                    help='Run just one tree; both retains the historical comparison behavior; selected runs the 18-input model')
parser.add_argument('--competition', type=Path,
                    help='Competition-input directory (required for --schema selected)')
args = parser.parse_args()
if args.schema == 'selected' and not args.competition:
    parser.error('--schema selected requires --competition')
schemas = ('34', '11') if args.schema == 'both' else (args.schema,)
project=Path(__file__).resolve().parent; root=project.parent; private=args.run.resolve(); source=private/'sources'; data=private/'last_final'
sys.path[:0]=[str(project),str(project/'pr53/web'),str(project/'replay_model'),str(root/'model')]
from prepare_fall_tree_inputs import validate, digest, ARCHIVE_SHA256
validate(root, source/'clean', data)
manifest=json.loads((private/'features/manifest.json').read_text(encoding='utf-8'))
if (digest(source/'clean/manifest.json') != manifest['source_manifest_sha256'] or
    digest(data/'manifest.json') != manifest['timetable_manifest_sha256'] or
    manifest['section_archive_sha256'] != ARCHIVE_SHA256):
 raise ValueError('Feature inputs changed; rebuild the Fall feature tables')
for name, expected in manifest['outputs'].items():
 if digest(private/'features'/name) != expected:
  raise ValueError('Fall features changed; rebuild them')
if digest(data/'fall_strict_option_clashes.csv') != manifest['outputs']['fall_strict_option_clashes.csv']:
 raise ValueError('Clash evidence does not match the current features')
model_metadata=json.loads((args.models/'training_metadata.json').read_text(encoding='utf-8'))
if model_metadata.get('training_sha256') != digest(root/'last_final_data/34 input clean data.csv'):
 raise ValueError('Models do not match the current approved training data')
for m in schemas:
 info=model_metadata['models'][m]
 if digest(args.models/info['model_file']) != info['model_sha256']:
  raise ValueError('A trained model has changed; retrain it')
import zipfile
archive=root/'last_final_data/other data/resis source tables.zip'
if digest(archive) != ARCHIVE_SHA256:raise ValueError('Historical section archive changed')
with zipfile.ZipFile(archive) as z:
 for name in ('sections.csv','meetings.csv','sharing_groups.csv','rooms.csv','course_sections_by_semester.csv'):
  if hashlib.sha256(z.read(name)).hexdigest() != digest(source/'resis'/name):
   raise ValueError('Section source files changed; prepare the run again')
from feasibility_stage import create_checker
from joint_stage import Resource
from candidate_evidence import SeatEvidence,RoomEvidence
from request_class_evidence import resolve_class_level
import system
from course_identity import course_key, group_allocator_resources, config_digest

def read(p):return pd.read_csv(p,dtype=str,keep_default_na=False)
def num(x):
 try:
  n=float(x)
  return int(n) if n.is_integer() else None
 except (TypeError,ValueError):return None
def sid(x):
 return str(x).removesuffix('.0')

term='202710'; sections=read(root/'last_final_data/allocator data.csv');sections=sections[sections.term_code.eq(term)].set_index('crn',drop=False)
assert sections.index.is_unique
meet=read(source/'resis/meetings.csv');meet=meet[meet.term_code.eq(term)]
groups=read(source/'resis/sharing_groups.csv');groups=groups[groups.term_code.eq(term)].set_index('sharing_group_id',drop=False)
assert groups.index.is_unique
frame=pd.read_pickle(private/'features/fall_option_frame.pkl')
table=pd.read_pickle(private/'features/fall_tree_inputs.pkl')
if args.updated_inputs:
 from validate_updated_inputs import load_updated
 if model_metadata.get('feature_version') != 'updated' or model_metadata.get('updated_manifest_sha256') != digest(args.updated_inputs/'manifest.json'):
  raise ValueError('Models and updated feature preparation do not match')
 table=load_updated(args.updated_inputs,'fall',table,root,run=private)
elif model_metadata.get('feature_version','original') != 'original':
 raise ValueError('Updated models require updated Fall inputs')
if 'selected' in schemas:
 comp=args.competition.resolve()/'fall-competition-features.csv'
 if digest(comp) != model_metadata.get('competition_fall_sha256'):
  raise ValueError('Competition features do not match the selected model metadata')
 extra=pd.read_csv(comp,dtype={'request_id':str}).set_index('request_id')
 from model_selection import COMPETITION_INPUTS
 if list(extra.columns)!=COMPETITION_INPUTS or not table.index.equals(extra.index):
  raise ValueError('Fall competition features do not match the selected 18-input contract or cohort')
 table=pd.concat([table.drop(columns=COMPETITION_INPUTS,errors='ignore'),extra],axis=1)
results_output=args.results_output.resolve() if args.results_output else data
if args.results_output:results_output.mkdir(parents=True,exist_ok=False)
if any((results_output/name).exists() for name in ('capacity_snapshot.csv','fall_34_system_results.csv','fall_11_system_results.csv')):
 raise ValueError('Choose a new results directory; earlier results must remain available for audit')
req=read(source/'clean/requests.csv').set_index('request_id',drop=False)
dec=read(source/'clean/decisions.csv').set_index('request_id',drop=False)
fall_enrollments=read(data/'fall_user_request_time_enrollments.csv')
assert len(table)==188 and table.index.is_unique
frame=frame[frame.request_id.isin(table.index)&~frame.is_new_section_option.astype(bool)].drop_duplicates(['request_id','option_id'])
raw_requests=[]
for rid in table.index:
 r=req.loc[rid];level,level_source=resolve_class_level(r,req)
 if rid=='202710-0235':level,level_source='E4','user_assumed_E4'  # User-approved assumption for this request only.
 raw_text=str(r.requested_crn_raw).strip();any_section=bool(re.fullmatch(r'all\s+sec(?:tions?)?\.?',raw_text,flags=re.I))
 explicit_crns=re.findall(r'(?<!\d)\d{5}(?!\d)',raw_text)
 available=set(frame.loc[frame.request_id.eq(rid),'option_id'].astype(str))
 requested_crns=sorted(set(explicit_crns)&available)
 held=fall_enrollments[fall_enrollments.student.eq(r.student)&fall_enrollments.course.eq(r.course)].crn.unique()
 wanted=set(requested_crns)|({sid(r.requested_crn)} if r.requested_crn else set())
 already=held[0] if len(held)==1 and (any_section or held[0] in wanted) else None
 raw_requests.append({'request_id':rid,'student':str(r.student),'term_code':term,'course':r.course,'is_lab':str(r.is_lab).lower()=='true','requested_crn':sid(r.requested_crn),
  'requested_crns':requested_crns,'any_section':any_section,'semester_type':'fall','class_level':level,
  'already_registered_crn':already,
  'class_level_source':level_source,
  'submitted_at':r.completion_time or None,'graduating_this_term':None,'technical_elective':None})
 raw_requests[-1]['course_group']=course_key(term,r.course)

resources={}; section_evidence={}; missing_reasons={}
from replay_capacity import cohort_snapshot,room_inventory,verify_proposals,CAPACITY_BASIS
capacity_snapshot,capacity_info=cohort_snapshot(sections,req,dec,table.index,term)
capacity_snapshot.to_csv(results_output/'capacity_snapshot.csv',index=False)
room_limits,rooms_by_section,room_issues=room_inventory(meet,capacity_snapshot,read(project/'fall_no_fixed_meetings.csv'))
(results_output/'room_resource_inventory.json').write_text(json.dumps(room_limits,indent=2),encoding='utf-8')
capacity_info.update(snapshot_sha256=digest(results_output/'capacity_snapshot.csv'),
 room_inventory_sha256=digest(results_output/'room_resource_inventory.json'),
 allocator_input_sha256=digest(root/'last_final_data/allocator data.csv'),
 selected_recorded_outcomes_sha256=digest(source/'clean/decisions.csv'))

def starting(crn):
 if crn not in capacity_snapshot.index or capacity_snapshot.loc[crn,'status']!='usable_conditional_reconstruction':return None
 return num(capacity_snapshot.loc[crn,'protected_background'])

def section_resource(crn):
 if crn in section_evidence or crn in missing_reasons:return
 problems=[]
 if crn not in sections.index:
  missing_reasons[crn]='Section missing from archived RESIS capacity table';return
 s=sections.loc[crn];cap=num(s.published_capacity_used);start=starting(crn)
 if cap is None or cap<=0:problems.append('published capacity missing or zero')
 if start is None or start<0:problems.append('background occupancy unresolved; original negative estimates remain flagged')
 if crn in room_issues:problems.append(room_issues[crn])
 roomkeys=[];evidence=[]
 for key in rooms_by_section.get(crn,[]):
  room=room_limits[key];remaining=room['remaining']
  resources[key]=Resource(remaining=remaining);roomkeys.append(key);evidence.append(RoomEvidence(key,remaining))
 if not roomkeys:problems.append('no complete room resources')
 if problems:
  missing_reasons[crn]='; '.join(sorted(set(problems)));return
 section_key='section:'+crn
 resources[section_key]=Resource(remaining=max(0,cap-start),balance_group=str(s.course),occupied=start,capacity=cap)
 section_evidence[crn]=(section_key,list(dict.fromkeys(roomkeys)),SeatEvidence(cap,start,tuple(evidence)))

checker=create_checker(source/'clean',confirmed_fall_dir=data)
original_checker_request=checker.request
checker_request_cache={}
def cached_checker_request(rid):
 if rid not in checker_request_cache:checker_request_cache[rid]=original_checker_request(rid)
 return checker_request_cache[rid]
checker.request=cached_checker_request

from proposal_timetables import load_versions
meeting_versions=load_versions(source/'clean',source/'resis',term,checker.confirmed_no_fixed)

options=[]
for r in frame.itertuples():
 crn=sid(r.option_id);section_resource(crn)
 option={'request_id':str(r.request_id),'term_code':term,'crn':crn,
         'proposal_meeting_versions':meeting_versions.get(crn,[None])}
 checked_request,checked_term=checker.request(str(r.request_id))
 switch=checker.option(checked_request,checked_term,crn).replaces
 if switch:option['switch_from_crn']=str(switch)
 if crn in section_evidence:
  a,b,c=section_evidence[crn];option.update(section_resource=a,room_resources=b,seat_evidence=c)
 else:option.update(resource_evidence_missing=missing_reasons[crn])
 options.append(option)

approved={key:num(sections.loc[key.removeprefix('section:'),'section_historical_over_capacity']) for key in resources if key.startswith('section:') and key.removeprefix('section:') in sections.index and num(sections.loc[key.removeprefix('section:'),'published_capacity_used']) not in (None,0) and num(sections.loc[key.removeprefix('section:'),'section_historical_over_capacity']) is not None}
limits={course:int(g.course_historical_over_capacity_total.iloc[0]) for course,g in sections.groupby('course') if num(g.course_historical_over_capacity_total.iloc[0]) is not None}
grouped_limits={}
for course,limit in limits.items():
 key=course_key(term,course);grouped_limits[key]=grouped_limits.get(key,0)+limit
limits=grouped_limits
resources,section_course_groups=group_allocator_resources(term,resources,room_limits)
categories=['requested section','another section','new section','rejected'];summary={}
for model in schemas:
 artifact=args.models/f'tree_{model}_inputs_final.joblib'; fitted=joblib.load(artifact); features=table[fitted['inputs']]
 features.to_csv(results_output/f'model_inputs_{model}.csv',index=True,index_label='request_id')
 if model == '11' and args.schema == '11':
  from model_selection import input_quality
  quality=input_quality(features)
  (results_output/'input_quality_11.json').write_text(json.dumps(quality,indent=2),encoding='utf-8')
  features.to_csv(results_output/'tree_inputs_11.csv',index=True,index_label='request_id')
 print('Running real Fall replay:',model,'inputs,',len(table),'requests and',len(options),'options',flush=True)
 result=system.run_system(term_code=term,checker=checker,features=features,requests=raw_requests,options=options,resources=resources,resource_term_code=term,model_artifact=artifact,historical_course_limits=limits,approved_section_expansions=approved,manual_choices={},section_course_groups=section_course_groups)
 if 'tree_extension' in result:
  (results_output/f'tree_extension_{model}.json').write_text(json.dumps(result['tree_extension'],indent=2),encoding='utf-8')
 capacity_audit=verify_proposals(result['proposals'],capacity_snapshot,room_limits,rooms_by_section)
 scenario_audit=verify_proposals(result['historical_expansion_scenario']['proposals'],capacity_snapshot,room_limits,rooms_by_section)
 (results_output/f'capacity_audit_{model}.json').write_text(json.dumps({'main':capacity_audit,'historical_expansion_scenario':scenario_audit},indent=2),encoding='utf-8')
 (results_output/f'combined_timetable_{model}.json').write_text(json.dumps({
  'main':result['combined_timetable'],
  'historical_expansion_scenario':result['historical_expansion_scenario']['combined_timetable'],
  'main_plus_pending_ties':result['pending_tie_combined_timetable']},indent=2),encoding='utf-8')
 proposals={o['request_id']:o for o in result['proposals']};pending={o['request_id']:o for o in result['pending_tie_proposals']};inc={}
 scenario=result['historical_expansion_scenario'];planned={o['request_id']:o for o in scenario['proposals']}
 for x in result['capacity_increase_requests']:inc.setdefault(x['request_id'],[]).append(x['crn'])
 predictions=result['tree_predictions'];records=[]
 for rid in table.index:
  o=proposals.get(rid);p=pending.get(rid);r=req.loc[rid];d=dec.loc[rid]
  checked_request,_=checker.request(rid)
  held=sorted(s.crn for s in checked_request.student.registrations if s.crn and s.codes & checked_request.codes)
  records.append({'request_id':rid,'student':r.student,'course':r.course,'requested_crn':r.requested_crn,'recorded_tree_label':table.loc[rid,'decision'],'recorded_outcome':d.outcome,'recorded_placed_crn':d.placed_crn,'tree_prediction':predictions[rid],'proposed_crn':o['crn'] if o else '', 'requested_section_in_timetable':result['requested_section_in_timetable'].get(rid,''),'switch_from_crn':o.get('switch_from_crn','') if o else '', 'existing_course_crns_in_timetable':'|'.join(held),'tentative_crn_pending_tie':p['crn'] if p else '', 'staff_review':result['staff_review'].get(rid,''),'capacity_increase_crns_for_review':'|'.join(inc.get(rid,[])), 'historical_expansion_scenario_crn':planned[rid]['crn'] if rid in planned else '', 'scenario_requires_staff_approval':rid in planned,'candidate_evidence_gaps':' | '.join(sorted({missing_reasons[sid(v)] for v in frame.loc[frame.request_id.eq(rid),'option_id'] if sid(v) in missing_reasons}))})
  records[-1].update(combined_proposal_clash=o.get('combined_proposal_clash') if o else None,
                     effective_clash=o.get('effective_clash') if o else None)
  records[-1]['course_group']=course_key(term,r.course)
  records[-1]['pipeline_route']=result.get('tree_extension',{}).get('routes',{}).get(rid,'legacy joint')
  records[-1]['proposal_origin']=o.get('proposal_origin','') if o else ''
 out=pd.DataFrame(records);out.to_csv(results_output/f'fall_{model}_system_results.csv',index=False)
 summary[model]={'requests':len(out),'tree_correct':int(out.tree_prediction.eq(out.recorded_tree_label).sum()),'tree_prediction_distribution':out.tree_prediction.value_counts().to_dict(),'proposed_sections':len(proposals),'requested_section_in_timetable_needs_review':len(result['requested_section_in_timetable']),'staff_review':len(result['staff_review']),'tie_requests':len({i for x in result['priority_ties'] for i in x['request_ids']}),'capacity_increase_request_count':len(inc),'selected_crn_agrees_recorded':int(((out.proposed_crn!='') & out.proposed_crn.eq(out.recorded_placed_crn)).sum()),'optimizer':result['optimizer_diagnostics'],'historical_expansion_scenario':{'proposals':len(planned),'all_require_staff_review':True,'added_seats':scenario['additional_seats_by_section'],'optimizer':scenario['optimizer_diagnostics']},'review_reasons':out.staff_review[out.staff_review.ne('')].value_counts().to_dict()}
 summary[model].update(requests_without_suggestion=len(out)-len(proposals),
  suggestions_requiring_staff_review=int((out.proposed_crn.ne('')&out.staff_review.ne('')).sum()),
  combined_timetable={k:v for k,v in result['combined_timetable'].items() if k not in ('overlap_pairs','unknown_pairs','requests_with_overlaps','requests_with_unknown_pairs','requests_with_unknown_student')},
  advisory_clash_priority=result['advisory_clash_priority'])
 if 'tree_extension' in result:
  ext=result['tree_extension']
  summary[model]['tree_extension']={k:ext[k] for k in ['route_counts','requested_section_suggestions','staff_override_suggestions','fixed_stage_suggestions','allocator_suggestions','joker_overrides_tree_category','requested_reservations_first']}
  summary[model]['tree_extension']['allocator_input_requests']=len(ext['allocator_input_request_ids'])
  summary[model]['tree_extension']['allocator_input_options']=ext['allocator_input_options']
 print(json.dumps(summary[model],indent=2),flush=True)
report={'cohort':'188 selected requests; 202710-0185 excluded','warning':'Conditional retrospective replay: selected placements are assumed included in the archive; noncohort seats are protected. No actual registrations changed.','model_role':model_metadata.get('baseline_type','trained decision tree'),'capacity_basis':CAPACITY_BASIS,'capacity_reconciliation':capacity_info,'options_checked':len(options),'resource_sections_complete':len(section_evidence),'resource_sections_incomplete':len(missing_reasons),'models':summary}
report['course_groups_sha256']=config_digest()
(results_output/'fall_final_system_replay.json').write_text(json.dumps(report,indent=2),encoding='utf8')


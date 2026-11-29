"""Run the approved tree -> joint optimizer comparison on 188 Fall requests.

All figures are retrospective. Unknown/negative evidence goes to staff review;
no new seats are silently authorized. No actual registrations are modified.
"""
import json,sys
import re
from collections import Counter
from pathlib import Path
import joblib
import pandas as pd

project=Path(__file__).resolve().parent; root=project.parent; private=root/'work/fall_private'; source=private/'sources'; data=private/'last_final'
# The organized Fall timetable was replaced after the current feature and
# option snapshots were built. Rebuild and validate every dependent input
# before enabling another replay; do not silently reuse the old predictions.
raise RuntimeError('Fall timetable was updated: rebuild tree inputs, clash evidence and allocator resources before replay.')
sys.path[:0]=[str(project),str(project/'pr53/web'),str(private/'pinned/model'),str(private/'pinned/pipeline')]
from feasibility_stage import create_checker
from joint_stage import Resource
from candidate_evidence import SeatEvidence,RoomEvidence
import system

def read(p):return pd.read_csv(p,dtype=str,keep_default_na=False)
def num(x):
 try:
  n=float(x)
  return int(n) if n.is_integer() else None
 except (TypeError,ValueError):return None
def sid(x):
 return str(x).removesuffix('.0')

term='202710'; sections=read(data/'allocator data with enrollment estimates.csv');sections=sections[sections.term_code.eq(term)].set_index('crn',drop=False)
assert sections.index.is_unique
meet=read(source/'resis/meetings.csv');meet=meet[meet.term_code.eq(term)]
groups=read(source/'resis/sharing_groups.csv');groups=groups[groups.term_code.eq(term)].set_index('sharing_group_id',drop=False)
assert groups.index.is_unique
frame=pd.read_pickle(private/'features/fall_option_frame.pkl')
table=pd.read_pickle(data/'fall_tree_inputs_new_timetable.pkl').drop(index='202710-0185')
req=read(source/'clean/requests.csv').set_index('request_id',drop=False)
dec=read(source/'clean/decisions.csv').set_index('request_id',drop=False)
fall_enrollments=read(data/'fall_user_request_time_enrollments.csv')
assert len(table)==188 and table.index.is_unique
frame=frame[frame.request_id.isin(table.index)&~frame.is_new_section_option.astype(bool)].drop_duplicates(['request_id','option_id'])
raw_requests=[]
for rid in table.index:
 r=req.loc[rid];level=r.class_code if r.class_code in {'E1','E2','E3','E4'} else 'graduate' if r.class_code in {'GR','PhD','PHD'} else None
 if rid=='202710-0235':level='E4'  # User-approved assumption for this request only.
 raw_text=str(r.requested_crn_raw).strip();any_section=bool(re.fullmatch(r'all\s+sec(?:tions?)?\.?',raw_text,flags=re.I))
 explicit_crns=re.findall(r'(?<!\d)\d{5}(?!\d)',raw_text)
 available=set(frame.loc[frame.request_id.eq(rid),'option_id'].astype(str))
 requested_crns=sorted(set(explicit_crns)&available)
 held=fall_enrollments[fall_enrollments.student.eq(r.student)&fall_enrollments.course.eq(r.course)].crn.unique()
 wanted=set(requested_crns)|({sid(r.requested_crn)} if r.requested_crn else set())
 already=held[0] if len(held)==1 and (any_section or held[0] in wanted) else None
 raw_requests.append({'request_id':rid,'term_code':term,'course':r.course,'requested_crn':sid(r.requested_crn),
  'requested_crns':requested_crns,'any_section':any_section,'semester_type':'fall','class_level':level,
  'already_registered_crn':already,
  'class_level_source':'user_assumed_E4' if rid=='202710-0235' else 'request_record',
  'submitted_at':r.completion_time or None,'graduating_this_term':None,'technical_elective':None})

resources={}; section_evidence={}; missing_reasons={}
def starting(crn):
 if crn not in sections.index:return None
 return num(sections.loc[crn,'estimated_start_enrollment_all_used_overrides'])
def section_resource(crn):
 if crn in section_evidence or crn in missing_reasons:return
 problems=[]
 if crn not in sections.index:
  missing_reasons[crn]='Section missing from archived RESIS capacity table';return
 s=sections.loc[crn];cap=num(s.published_capacity_used);start=starting(crn)
 if cap is None or cap<=0:problems.append('published capacity missing or zero')
 if start is None or start<0:problems.append('starting enrollment unknown or negative')
 ms=meet[meet.crn.eq(crn)]
 if ms.empty:problems.append('section meetings missing')
 roomkeys=[];evidence=[]
 for idx,m in ms.iterrows():
  physical=num(m.room_capacity);gid=m.sharing_group_id
  if not m.room or m.room.upper()=='TBA' or physical is None or physical<=0:
   problems.append('meeting room or room capacity unknown');continue
  if not m.days or not m.start_24 or not m.end_24:
   problems.append('meeting time unknown');continue
  if gid:
   if gid not in groups.index:problems.append('shared room record missing');continue
   g=groups.loc[gid]; members=g.crns.split(); starts=[starting(x) for x in members]
   if g.exact_same_time!='yes' or crn not in members or any(v is None or v<0 for v in starts):
    problems.append('shared room starting occupancy unknown');continue
   archived=[num(sections.loc[x,'enrolled']) if x in sections.index else None for x in members]
   if any(v is None for v in archived) or sum(archived)!=num(g.total_enrolled):
    problems.append('shared room enrollment does not reconcile');continue
   occupied=sum(starts);key='shared:'+gid
  else:
   if start is None or start<0:continue
   occupied=start;key='meeting:'+crn+':'+str(idx)
  remaining=max(0,physical-occupied)
  if key in resources and resources[key].remaining!=remaining:problems.append('shared room resource disagrees');continue
  resources[key]=Resource(remaining=remaining);roomkeys.append(key);evidence.append(RoomEvidence(str(m.meeting_type),remaining))
 if not roomkeys:problems.append('no complete room resources')
 if problems:
  missing_reasons[crn]='; '.join(sorted(set(problems)));return
 section_key='section:'+crn
 resources[section_key]=Resource(remaining=max(0,cap-start),balance_group=str(s.course),occupied=start,capacity=cap)
 section_evidence[crn]=(section_key,list(dict.fromkeys(roomkeys)),SeatEvidence(cap,start,tuple(evidence)))

checker=create_checker(source/'clean',confirmed_fall_dir=data,historical_dir=source/'request_time')
original_checker_request=checker.request
checker_request_cache={}
def cached_checker_request(rid):
 if rid not in checker_request_cache:checker_request_cache[rid]=original_checker_request(rid)
 return checker_request_cache[rid]
checker.request=cached_checker_request

options=[]
for r in frame.itertuples():
 crn=sid(r.option_id);section_resource(crn)
 option={'request_id':str(r.request_id),'term_code':term,'crn':crn}
 checked_request,checked_term=checker.request(str(r.request_id))
 switch=checker.option(checked_request,checked_term,crn).replaces
 if switch:option['switch_from_crn']=str(switch)
 if crn in section_evidence:
  a,b,c=section_evidence[crn];option.update(section_resource=a,room_resources=b,seat_evidence=c)
 else:option.update(resource_evidence_missing=missing_reasons[crn])
 options.append(option)

limits={course:int(g.course_historical_over_capacity_total.iloc[0]) for course,g in sections.groupby('course') if num(g.course_historical_over_capacity_total.iloc[0]) is not None}
categories=['requested section','another section','new section','rejected'];summary={}
for model in ('34','11'):
 artifact=data/f'tree_{model}_inputs_final.joblib'; fitted=joblib.load(artifact); features=table[fitted['inputs']]
 print('Running real Fall replay:',model,'inputs,',len(table),'requests and',len(options),'options',flush=True)
 result=system.run_system(term_code=term,checker=checker,features=features,requests=raw_requests,options=options,resources=resources,resource_term_code=term,model_artifact=artifact,historical_course_limits=limits)
 proposals={o['request_id']:o for o in result['proposals']};pending={o['request_id']:o for o in result['pending_tie_proposals']};inc={}
 scenario=result['historical_expansion_scenario'];planned={o['request_id']:o for o in scenario['proposals']}
 for x in result['capacity_increase_requests']:inc.setdefault(x['request_id'],[]).append(x['crn'])
 predictions=result['tree_predictions'];records=[]
 for rid in table.index:
  o=proposals.get(rid);p=pending.get(rid);r=req.loc[rid];d=dec.loc[rid]
  checked_request,_=checker.request(rid)
  held=sorted(s.crn for s in checked_request.student.registrations if s.crn and s.codes & checked_request.codes)
  records.append({'request_id':rid,'student':r.student,'course':r.course,'requested_crn':r.requested_crn,'recorded_tree_label':table.loc[rid,'decision'],'recorded_outcome':d.outcome,'recorded_placed_crn':d.placed_crn,'tree_prediction':predictions[rid],'proposed_crn':o['crn'] if o else '', 'requested_section_in_timetable':result['requested_section_in_timetable'].get(rid,''),'switch_from_crn':o.get('switch_from_crn','') if o else '', 'existing_course_crns_in_timetable':'|'.join(held),'tentative_crn_pending_tie':p['crn'] if p else '', 'staff_review':result['staff_review'].get(rid,''),'capacity_increase_crns_for_review':'|'.join(inc.get(rid,[])), 'historical_expansion_scenario_crn':planned[rid]['crn'] if rid in planned else '', 'scenario_requires_staff_approval':rid in planned,'candidate_evidence_gaps':' | '.join(sorted({missing_reasons[sid(v)] for v in frame.loc[frame.request_id.eq(rid),'option_id'] if sid(v) in missing_reasons}))})
 out=pd.DataFrame(records);out.to_csv(data/f'fall_{model}_system_results.csv',index=False)
 summary[model]={'requests':len(out),'tree_correct':int(out.tree_prediction.eq(out.recorded_tree_label).sum()),'tree_prediction_distribution':out.tree_prediction.value_counts().to_dict(),'proposed_sections':len(proposals),'requested_section_in_timetable_needs_review':len(result['requested_section_in_timetable']),'staff_review':len(result['staff_review']),'tie_requests':len({i for x in result['priority_ties'] for i in x['request_ids']}),'capacity_increase_request_count':len(inc),'selected_crn_agrees_recorded':int(((out.proposed_crn!='') & out.proposed_crn.eq(out.recorded_placed_crn)).sum()),'optimizer':result['optimizer_diagnostics'],'historical_expansion_scenario':{'proposals':len(planned),'all_require_staff_review':True,'added_seats':scenario['additional_seats_by_section'],'optimizer':scenario['optimizer_diagnostics']},'review_reasons':out.staff_review[out.staff_review.ne('')].value_counts().to_dict()}
 print(json.dumps(summary[model],indent=2),flush=True)
report={'cohort':'188 selected requests; 202710-0185 excluded','warning':'Retrospective reconstruction; test data previously examined. Negative estimates remain review. Historical evidence is not a prospective snapshot. No actual registrations changed.','options_checked':len(options),'resource_sections_complete':len(section_evidence),'resource_sections_incomplete':len(missing_reasons),'models':summary}
(data/'fall_final_system_replay.json').write_text(json.dumps(report,indent=2),encoding='utf8')

"""Check whether timing disagreements can affect clash status; do not choose a source."""
from pathlib import Path
from collections import Counter
import sys,json,hashlib
import pandas as pd
root=Path(__file__).resolve().parent.parent/'work/fall_private';sys.path.insert(0,str(root/'pinned/model'))
from capsis_model.schedules import load_section_meetings,timed_meetings
from meeting_policy import has_confirmed_no_fixed_meeting
data=root/'last_final';source=root/'sources'
raise RuntimeError('Fall timetable was updated: rebuild the clash diagnostic from the current organized timetable before use.')
policy_path=Path(__file__).resolve().parent/'fall_no_fixed_meetings.csv'
local_policy=data/'fall_confirmed_no_fixed_meetings.csv'
local_policy.write_bytes(policy_path.read_bytes())
req=pd.read_csv(source/'clean/requests.csv',dtype=str,keep_default_na=False).set_index('request_id')
en=pd.read_csv(data/'fall_user_request_time_enrollments.csv',dtype=str,keep_default_na=False)
if not {'meeting_status','timed_meetings','untimed_components'} <= set(en):
 raise ValueError('Timetable completeness metadata is required')
held=pd.read_csv(data/'fall_user_request_time_meetings.csv',dtype=str,keep_default_na=False)
confirmed=pd.read_csv(local_policy,dtype=str,keep_default_na=False)
required={'term_code','course','crn','meeting_mode','evidence'}
if not required <= set(confirmed) or not confirmed.meeting_mode.eq('online_no_fixed_meeting').all() or not confirmed.evidence.eq('user_confirmed').all():
 raise ValueError('Invalid confirmed no-fixed-meeting evidence')
untimed_confirmed=set(zip(confirmed.term_code,confirmed.course,confirmed.crn))
section=load_section_meetings(source/'clean',source/'resis');section=section[section.term_code.eq('202710')]
versions={}; source_versions={}
for crn,rows in section.groupby('crn'):
 times=[];per_source=[];good=True
 for _,s in rows.groupby('meeting_source'):
  s=s.copy();s['meeting_evidence_issue']=''
  t=timed_meetings(s)
  if t is None:good=False;break
  times.extend(t);per_source.append(t)
 if good:
  versions[crn]=list(dict.fromkeys(times));source_versions[crn]=per_source
students={s:g for s,g in en.groupby('student')};meetings={(s,c):timed_meetings(g) for (s,c),g in held.groupby(['student','crn'])}
strict=pd.read_csv(data/'fall_strict_option_clashes.csv',dtype={'request_id':str,'option_id':str})
opt=pd.read_pickle(root/'features/fall_option_frame.pkl');opt=opt[~opt.is_new_section_option.astype(bool)][['request_id','option_id']].drop_duplicates().merge(strict,on=['request_id','option_id'],how='left',validate='one_to_one')
def overlaps(a,b):return any(x[0]==y[0] and max(x[1],y[1])<min(x[2],y[2]) for x in a for y in b)
evidence=[]
for r in opt.itertuples():
 if r.request_id=='202710-0185':continue
 row=req.loc[r.request_id]; student=row.student; status='strict_known' if pd.notna(r.clash_minutes) else 'unresolved'
 if status=='unresolved' and r.option_id in versions and student in students:
  for e in students[student].itertuples():
   if e.course in {row.course,row.cross_listed_as}:continue
   m=meetings.get((student,e.crn))
   if m and all(overlaps(candidate,m) for candidate in source_versions[r.option_id]):
    status='proven_overlap_all_observed_candidate_versions';break
 if status=='unresolved' and r.option_id in versions and student in students:
  others=[];ok=True
  for e in students[student].itertuples():
   if e.course in {row.course,row.cross_listed_as}:continue
   if has_confirmed_no_fixed_meeting(e,untimed_confirmed):
    continue
   if e.meeting_status != 'timed' or e.untimed_components != '0':ok=False;break
   m=meetings.get((student,e.crn))
   if m is None:ok=False;break
   if e.crn in set(section.crn) and e.crn not in versions:ok=False;break
   others.extend(m);others.extend(versions.get(e.crn,[]))
  if ok and not overlaps(versions[r.option_id],others):status='proven_no_overlap_all_observed_versions'
 evidence.append({'request_id':r.request_id,'option_id':r.option_id,'strict_clash_minutes':r.clash_minutes,'diagnostic_status':status})
out=pd.DataFrame(evidence);print('options',out.diagnostic_status.value_counts().to_dict())
for model in ('34','11'):
 result_path=data/f'fall_{model}_system_results.csv'
 if not result_path.exists():continue
 result=pd.read_csv(result_path,dtype=str,keep_default_na=False)
 review=result[result.staff_review.eq('Semester, class level, or clash status needs review.')]
 counts=Counter()
 for r in review.itertuples():
  subset=out[out.request_id.eq(r.request_id)]
  subset=subset[subset.option_id.eq(r.requested_crn)] if r.tree_prediction=='requested section' else subset[~subset.option_id.eq(r.requested_crn)]
  if (subset.diagnostic_status=='proven_no_overlap_all_observed_versions').any():counts['at_least_one_option_recovered']+=1
  if len(subset) and (subset.diagnostic_status!='unresolved').all():counts['all_relevant_options_determined']+=1
 print(model,'reviews',len(review),dict(counts))
out.to_csv(data/'fall_robust_clash_diagnostic.csv',index=False)
sources=['sources/clean/requests.csv','sources/clean/meetings.csv','sources/resis/meetings.csv',
         'last_final/fall_user_request_time_enrollments.csv','last_final/fall_user_request_time_meetings.csv',
         'last_final/fall_strict_option_clashes.csv','last_final/fall_confirmed_no_fixed_meetings.csv','features/fall_option_frame.pkl']
manifest={p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in sources}
manifest['last_final/fall_robust_clash_diagnostic.csv']=hashlib.sha256((data/'fall_robust_clash_diagnostic.csv').read_bytes()).hexdigest()
(data/'fall_robust_clash_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')

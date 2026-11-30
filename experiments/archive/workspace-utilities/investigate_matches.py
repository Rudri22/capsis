import sys, tempfile, zipfile, re, json
from pathlib import Path
from dataclasses import replace
import pandas as pd
root = Path(__file__).resolve().parent/'capsis'
sys.path[:0] = [str(root/'last-and-final-system'), str(root/'pipeline')]
from audit_branch_inputs import inspect_branch
from capsis_data.build import build_requests, build_enrollments, build_sections, build_overrides, augment_sections
from capsis_data.labels import build_decisions
from capsis_data.terms import TERMS
_, mapping = inspect_branch(root)
train=pd.read_csv(root/'last_final_data/34 input clean data.csv',dtype=str,keep_default_na=False)
tt=pd.read_csv(root/'last_final_data/training data time tables.csv',dtype=str,keep_default_na=False).set_index('Request ID')
with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(root/'last_final_data/real department data.zip') as z:
 for term in ('202520','202610','202620'):
  folder=Path(temp)/term;folder.mkdir()
  for n in z.namelist():
   if n.startswith(term+'/') and n.endswith('.xlsx'):(folder/Path(n).name).write_bytes(z.read(n))
  config=replace(TERMS[term],student_schedule='Student*.xlsx',schedule='*chedule*.xlsx',overrides='Overrides*.xlsx')
  forms=tuple(replace(f,file='*Labs*' if f.is_lab else '*courses*') for f in config.forms)
  raw=build_requests(replace(config,forms=forms),str(folder),lambda sid:'raw-'+sid,[])
  en,meet,known=build_enrollments(config,str(folder),lambda sid:'raw-'+sid)
  sec,ms=build_sections(config,str(folder),[])
  ov=build_overrides(config,str(folder),lambda sid:'raw-'+sid)
  sec,ms=augment_sections(sec,ms,raw,ov,en,meet,config,[])
  dec=build_decisions(raw,sec,en,ov,known,config.crn_aliases)
  placed=dec.merge(raw[['request_id','student']],on='request_id')
  grants=placed[placed.outcome.str.startswith('placed')].groupby('student').placed_crn.apply(set).to_dict()
  raw['mapped']=raw.student.map(mapping).fillna('')
  pairs=set(zip(raw.mapped,raw.course))
  ref=train[train.term_code.eq(term)]
  missing=ref[[p not in pairs for p in zip(ref.student,ref.course)]]
  ensets=en.groupby('student').crn.apply(set).to_dict()
  for r in missing.itertuples():
   row=tt.loc[r.request_id];crns=set(re.findall(r'CRN (\d{5})',row['Timetable without identified granted sections']))
   cand=raw[raw.course.eq(r.course) & ~raw.student.isin(mapping)]
   sched=cand[cand.student.map(lambda s: bool(crns) and crns <= ensets.get(s,set()))]
   show=sched if crns else cand
   if not crns:
    print('TARGET',r.request_id,{k:getattr(r,k) for k in ('n_submissions','submit_rank','requests_this_term','asked_time_rank','asked_fill_rank','asked_section_requests_per_seat','asked_room_slack','asked_free_seats_at_open')})
    print('SOURCE', [{'ordinal':x.request_id,'major':x.major,'class':x.class_code,'staff':x.staff_added,'crn':x.requested_crn,'n_submissions':x.n_submissions,'requests':x.requests_this_term,'error_type':x.error_type} for x in show.itertuples()])
   print(json.dumps({'request':r.request_id,'course':r.course,'major':r.major,'class':r.class_level,'status':row['Timetable status'],'retained':len(crns),'unmapped_course_candidates':len(cand),'schedule_subset_candidates':len(sched),'source_candidates':[{'ordinal':x.request_id,'major':x.major,'class':x.class_code,'staff':x.staff_added,'final_sections':len(ensets.get(x.student,set())),'exact_reconstruction':(ensets.get(x.student,set())-grants.get(x.student,set()))==crns,'override_profiles':ov[ov.student.eq(x.student)][[c for c in ('major','class_code','class_raw') if c in ov]].drop_duplicates().to_dict('records')} for x in show.itertuples()]},default=str))

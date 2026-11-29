"""Build the selected Fall timetable reference from the organized department bundle.

For each student, remove exact CRNs recorded as granted for any selected request.
No section is guessed for a missing grant CRN; original workbooks remain intact.
"""
from pathlib import Path
from collections import Counter
import csv,hashlib,io,json,re,zipfile
import pandas as pd

project=Path(__file__).resolve().parent;root=project.parent
private=root/'work/fall_private';data=private/'last_final';source=private/'sources/clean'
organized=root/'last_final_data/testing data timetables.csv'
bundle=root/'last_final_data/real department data.zip'
test=pd.read_csv(organized,dtype=str,keep_default_na=False)
assert len(test)==188 and test['Request ID'].is_unique and test['Student pseudonym'].nunique()==145
with zipfile.ZipFile(bundle) as z:
 names=[n for n in z.namelist() if n=='202710/Student timetable 202710.xlsx']
 assert len(names)==1
 raw=z.read(names[0]); manifest=json.loads(z.read('manifest.json'))
 recorded=[x for x in manifest['sources'] if x['semester']=='202710' and x['filename']=='Student timetable 202710.xlsx']
 assert len(recorded)==1 and hashlib.sha256(raw).hexdigest()==recorded[0]['sha256']
 timetable=pd.read_excel(io.BytesIO(raw),dtype=str).fillna('')
assert set(timetable.TERM_CODE_KEY)=={'202710'} and not timetable.duplicated(['ID','CRN_KEY']).any()
requests=pd.read_csv(source/'requests.csv',dtype=str,keep_default_na=False).set_index('request_id')
decisions=pd.read_csv(source/'decisions.csv',dtype=str,keep_default_na=False).set_index('request_id')
ids=set(test['Request ID']);assert ids<=set(requests.index) and ids<=set(decisions.index)
grants={};unknown=set()
for row in test.to_dict('records'):
 rid=row['Request ID'];r=requests.loc[rid];d=decisions.loc[rid]
 assert r.student==d.student==row['Student pseudonym'] and r.course==row['Requested course'] and r.term_code=='202710'
 if d.outcome.startswith('placed'):
  crn=d.placed_crn.strip().removesuffix('.0')
  if re.fullmatch(r'\d{5}',crn):grants.setdefault(r.student,set()).add(crn)
  else:unknown.add(r.student)

daycols=[('MONDAY','M'),('TUESDAY','T'),('WEDNESDAY','W'),('THURSDAY','R'),('FRIDAY','F'),('SATURDAY','S'),('SUNDAY','U')]
policy=pd.read_csv(project/'fall_no_fixed_meetings.csv',dtype=str,keep_default_na=False)
assert policy.term_code.eq('202710').all() and policy.evidence.eq('user_confirmed').all()
no_fixed=set(zip(policy.course,policy.crn))
def minute(value):
 s=str(value).strip().removesuffix('.0')
 if not s or not s.isdigit() or len(s)>4:return None
 s=s.zfill(4);h,m=int(s[:2]),int(s[2:]);return h*60+m if h<24 and m<60 else None
def clock(n):return f'{n//60:02d}:{n%60:02d}'

records=[];meeting_rows=[];removed=[]
selected_students=set(test['Student pseudonym'])
for r in timetable.to_dict('records'):
 sid=r['ID'];crn=r['CRN_KEY'].removesuffix('.0');course=(r['SUBJ_CODE'].strip()+' '+r['CRSE_NUMBER'].strip()).strip()
 if sid not in selected_students:continue
 if crn in grants.get(sid,set()):
  removed.append({'student':sid,'crn':crn,'course':course});continue
 timed=[];bad=0
 for i in range(1,6):
  days=''.join(letter for col,letter in daycols if str(r.get(f'{col}_IND{i}','')).strip())
  a,b=r.get(f'BEGIN_TIME{i}',''),r.get(f'END_TIME{i}','');start,end=minute(a),minute(b)
  if not days and not str(a).strip() and not str(b).strip():continue
  if days and start is not None and end is not None and start<end:
   item=(days,start,end)
   if item not in timed:timed.append(item)
  else:bad+=1
 if timed and not bad:status='timed'
 elif not timed and not bad and (course,crn) in no_fixed:status='user_confirmed_no_fixed_meeting'
 else:status='meeting time unavailable'
 desc='; '.join(f'{days} {clock(start)}-{clock(end)}' for days,start,end in timed)
 if status=='user_confirmed_no_fixed_meeting':desc='no fixed meeting time (user confirmed)'
 if not desc:desc='meeting time unavailable'
 if timed and bad:desc+='; additional meeting time unavailable'
 records.append({'term_code':'202710','student':sid,'crn':crn,'course':course,'meeting_status':status,'display':f'{course} (CRN {crn}) [{desc}]'})
 for days,start,end in timed:
  meeting_rows.append({'term_code':'202710','student':sid,'crn':crn,'course':course,'days':days,'start_minute':start,'end_minute':end})
rows=pd.DataFrame(records);rem=pd.DataFrame(removed)
assert not rows.duplicated(['student','crn']).any()
removed_pairs=set(zip(rem.student,rem.crn)) if len(rem) else set()
assert all(crn not in grants.get(student,set()) for student,crn in zip(rows.student,rows.crn))
out=[]
for r in test.to_dict('records'):
 sid=r['Student pseudonym'];mine=rows[rows.student.eq(sid)].sort_values(['course','crn']);had=(timetable.ID==sid).any()
 status='Source timetable unavailable' if not had else 'No retained sections; completeness unknown' if mine.empty else 'Source timetable with identified grants removed'
 if sid in unknown:status+='; a grant CRN is unknown'
 out.append({'Semester':'Fall 2026-27','Term code':'202710','Request ID':r['Request ID'],
             'Student pseudonym':sid,'Requested course':r['Requested course'],'Timetable status':status,
             'Retained sections':len(mine),'Sections without meeting times':int(mine.meeting_status.eq('meeting time unavailable').sum()),
             'Timetable without identified granted sections':' | '.join(mine.display)})
assert len(out)==188 and len({r['Student pseudonym'] for r in out})==145
outpath=data/'fall_testing_timetables_no_recorded_grants.csv'
with outpath.open('w',newline='',encoding='utf-8-sig') as f:
 writer=csv.DictWriter(f,fieldnames=list(out[0]));writer.writeheader();writer.writerows(out)
rows.drop(columns='display').to_csv(data/'fall_no_grants_enrollments.csv',index=False)
pd.DataFrame(meeting_rows,columns=['term_code','student','crn','course','days','start_minute','end_minute']).to_csv(data/'fall_no_grants_meetings.csv',index=False)
summary={'requests':len(out),'students':len(selected_students),'source_students':timetable[timetable.ID.isin(selected_students)].ID.nunique(),
 'source_student_section_pairs':int(timetable.ID.isin(selected_students).sum()),'removed_unique_student_section_pairs':len(removed_pairs),
 'students_with_removed_grants':len(set(x['student'] for x in removed)),
 'request_rows_for_students_with_removed_grants':sum(r['Student pseudonym'] in {x['student'] for x in removed} for r in out),
 'retained_unique_student_section_pairs':len(rows),'statuses':dict(Counter(r['Timetable status'] for r in out)),
 'students_with_unknown_grant_crn':len(unknown),'grant_scope':'selected 188 requests only',
 'source_workbook_sha256':hashlib.sha256(raw).hexdigest(),'output_sha256':hashlib.sha256(outpath.read_bytes()).hexdigest(),
 'note':'Exact recorded grant CRNs removed; source completeness and other later changes cannot be established by subtraction alone.'}
assert summary['source_student_section_pairs']==summary['removed_unique_student_section_pairs']+summary['retained_unique_student_section_pairs']
(data/'fall_no_grants_audit.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
print(json.dumps(summary,indent=2))

"""Assemble Spring 202720 clean source tables from the uploaded files + RESIS schedule.

Mirrors prepare_fall_source_tables.py but without the Fall-only parts (the 188
identity audit, the testing-timetables reference, Fall request corrections). Uses
a deterministic pseudonym so no raw student IDs are written. Builds decisions from
the student schedule (enrollments), so if Spring is already decided this is a
labelled test set; otherwise outcomes come out as unplaced.
"""
import hashlib, sys, shutil
from pathlib import Path
import pandas as pd

ROOT = Path('/home/claude/capsis')
sys.path.insert(0, str(ROOT/'pipeline'))
sys.path.insert(0, str(ROOT/'model'))
from capsis_data.build import (build_sections, build_requests, build_enrollments,
                               build_overrides, augment_sections)
from capsis_data.labels import build_decisions, build_options
from capsis_data.terms import Term, Form

UP = Path('/mnt/user-data/uploads')
BUILD = Path('/home/claude/spring-build')
FOLDER = BUILD/'DataSet - SPRING'
OUT = BUILD/'clean'

# --- organize the source files into a term folder with clean names ---
if FOLDER.exists(): shutil.rmtree(FOLDER)
FOLDER.mkdir(parents=True)
# courses form names its ID column "ID No."; the labs form uses "ID number".
# Normalize so build_requests' sheet pre-filter recognizes both.
_courses = pd.read_excel(UP/'2a4006c9-Spring_2026-2027_registration_-_EECE_courses__Undergraduate_and_Graduate_all_Levels1-345.xlsx')
_courses = _courses.rename(columns={'ID No.': 'ID number'})
_courses.to_excel(FOLDER/'Spring 2026-2027 registration - EECE courses(1-345).xlsx', sheet_name='Sheet1', index=False)
shutil.copy(UP/'d4f6096e-Spring_2026-2027_registration_-_EECE_Labs__UG_all_levels1-107.xlsx',
            FOLDER/'Spring 2026-2027 registration - EECE Labs(1-107).xlsx')
shutil.copy(UP/'bf28dea9-Student_Course_Schedule_-_202720.xlsx',
            FOLDER/'Student Course Schedule 202720.xlsx')
shutil.copy(BUILD/'Spring 202720 Schedule.xlsx', FOLDER/'Spring 202720 Schedule.xlsx')
# empty overrides (only fed the dropped estimated_openings feature)
pd.DataFrame(columns=['ID','MAJR_CODE','LEVL_CODE','CLAS_CODE','ROVR_CODE','USED',
                      'SUBJ_CODE','CRSE_NUMB','SEC_NUMBER','CRN','USER','ACTIVITY_DATE']
            ).to_excel(FOLDER/'Overrides Spring.xlsx', index=False)

term = Term(
    code='202720', academic_year='2026-27', term_type='spring', folder='DataSet - SPRING',
    forms=(Form('Spring 2026-2027 registration - EECE courses(1-345).xlsx', master='Sheet1'),
           Form('Spring 2026-2027 registration - EECE Labs(1-107).xlsx', master='Sheet1', is_lab=True)),
    schedule='Spring 202720 Schedule.xlsx',
    overrides='Overrides Spring.xlsx',
    student_schedule='Student Course Schedule 202720.xlsx',
    schedule_header_row=3,
)

def pseudo(sid):
    return 'S' + hashlib.sha1(str(sid).encode()).hexdigest()[:10]

issues = []
sections, meetings = build_sections(term, str(FOLDER), issues)
print('sections:', len(sections), '| EECE courses:', sections.course.nunique())
requests = build_requests(term, str(FOLDER), pseudo, issues)
# Spring forms use registrar class codes; the model's scale is E1-E4/GR/PhD.
# Department mapping (Karen, 1 Dec 2026): SO->E1, JR->E2, SR->E3, S4->E4.
from capsis_model.cleaning import LEVEL_OF
REG_TO_E = {'SO':'E1','JR':'E2','SR':'E3','S4':'E4','GR':'GR','PHD':'PhD','PhD':'PhD'}
for cc in ('class_code','class_raw'):
    if cc in requests:
        requests[cc] = requests[cc].map(lambda x: REG_TO_E.get(str(x).strip(), x))
requests['class_level'] = requests['class_code'].map(LEVEL_OF)
print('requests:', len(requests), '| students:', requests.student.nunique(),
      '| class_level set:', requests['class_level'].notna().sum(), '/', len(requests))
enrollments, enr_meetings, sched_students = build_enrollments(term, str(FOLDER), pseudo)
print('enrollments:', len(enrollments), '| schedule students:', len(sched_students))
overrides = build_overrides(term, str(FOLDER), pseudo)
if overrides.empty:  # keep the schema so downstream reads of overrides.csv have the columns
    overrides = pd.DataFrame(columns=['student','course','crn','section','override_code','used',
                                      'class_code_registrar','activity_date','term_code',
                                      'academic_year','term_type'])
sections, meetings = augment_sections(sections, meetings, requests, overrides,
                                      enrollments, enr_meetings, term, issues)
decisions = build_decisions(requests, sections, enrollments, overrides, sched_students, term.crn_aliases)
print('decisions:', len(decisions), '| outcomes:', decisions.outcome.value_counts().to_dict())
options = build_options(requests, decisions, sections, meetings, enr_meetings)
decisions = requests[['request_id','term_code','academic_year','term_type','student',
                      'course','requested_crn','error_type']].merge(decisions, on='request_id', validate='one_to_one')
requests = requests.drop(columns=['staff_texts'])
tables = dict(sections=sections, meetings=meetings, requests=requests, enrollments=enrollments,
              enrollment_meetings=enr_meetings, overrides=overrides, decisions=decisions, options=options)
if OUT.exists(): shutil.rmtree(OUT)
OUT.mkdir(parents=True)
for name, t in tables.items():
    t.to_csv(OUT/f'{name}.csv', index=False)
print('\nwrote clean tables to', OUT)
if issues:
    print('issues:', len(issues)); [print('  -', i) for i in issues[:8]]

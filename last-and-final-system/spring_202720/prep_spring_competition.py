"""Build the 3 selected competition inputs for Spring via competition_inputs.build(),
using the real PR#53 feasibility checker (same setup as run_prepared_fall)."""
import sys, warnings
from pathlib import Path
warnings.filterwarnings('ignore')
import pandas as pd, numpy as np
ROOT = Path('/home/claude/capsis')
# Live-pipeline import order: allocation from replay_model (no AllocationTimeout),
# feasibility/trees from model/, capsis_allocation from pinned pr53/web.
sys.path[:0] = [str(ROOT/'last-and-final-system'),
                str(ROOT/'last-and-final-system/pr53/web'),
                str(ROOT/'last-and-final-system/replay_model'),
                str(ROOT/'model')]
import competition_inputs as ci
from feasibility_stage import create_checker
from updated_inputs import check_candidates, audit_records

BUILD = Path('/home/claude/spring-build'); CLEAN = BUILD/'clean'
table = pd.read_csv(BUILD/'features/spring_request_table.csv', dtype={'request_id':str}).set_index('request_id')
requests = pd.read_csv(CLEAN/'requests.csv', dtype=str, keep_default_na=False)
requests = requests[requests['request_id'].isin(table.index)].copy()
sections = pd.read_csv(CLEAN/'sections.csv', dtype=str, keep_default_na=False)
inventory = sections[['term_code','course','crn']].copy()
meetings = pd.read_csv(CLEAN/'meetings.csv')
enr_m = pd.read_csv(CLEAN/'enrollment_meetings.csv', dtype=str, keep_default_na=False)

# candidates: each request's course sections
secbycourse = {(t,c): g for (t,c), g in sections.groupby(['term_code','course'])}
pairs = []
for row in requests.itertuples():
    g = secbycourse.get((row.term_code, row.course))
    if g is None: continue
    for s in g.itertuples():
        pairs.append(dict(request_id=row.request_id, option_id=s.crn, term_code=s.term_code, days=s.days))
candidates = pd.DataFrame(pairs).drop_duplicates(['request_id','option_id'])

# real preliminary feasibility checks (PR#53 rules; prereqs off, clashes as warnings)
checker = create_checker(str(CLEAN))
checks = audit_records(check_candidates(checker, candidates))

# timetable dict: each student's OTHER-course meeting slots
req_student = {r.request_id: (r.term_code, r.student, r.course) for r in requests.itertuples()}
by_student = {}
for r in enr_m.itertuples():
    by_student.setdefault((r.term_code, r.student), []).append((r.course, r.crn, r.days, r.start_minute, r.end_minute))
timetable = {}
for rid,(term,student,course) in req_student.items():
    entries = []
    for (c, crn, days, s, e) in by_student.get((term, student), []):
        if c == course: continue
        try: slots = [(d, float(s), float(e)) for d in str(days) if d.strip()]
        except: slots = []
        entries.append((c, crn, slots))
    timetable[rid] = (term, entries)

notes = pd.DataFrame(columns=['joker_in_student_note','joker_in_department_note','joker_in_crn_cell'])
openings = pd.DataFrame(columns=['term_code','course','estimated_openings'])

out, _audit = ci.build(table[['term_code','course']].copy(), requests, inventory, candidates, checks,
               meetings, timetable, openings, notes)
SEL = ['requested_crn_requests','higher_priority_competitors','clash_free_alternatives']
print('coverage:', {c: round(float(out[c].notna().mean()),3) for c in SEL})
out[SEL].to_csv(BUILD/'features/spring_competition.csv')
print(out[SEL].describe().round(2).to_string())
print(out[SEL].head(8).to_string())

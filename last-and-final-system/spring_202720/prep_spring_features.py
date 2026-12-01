"""Build the Spring 202720 base model inputs using the real feature pipeline.

Injects Spring rows into the RESIS section/meeting tables (published seat limit
as the room-size proxy, so room_slack=0 -> room space = published seats), builds
the student-timetable schedule copies from the Spring enrollments, then runs
trees.load_frame + trees.request_table for term 202720.
"""
import json, sys, shutil, zipfile, tempfile
from pathlib import Path
import pandas as pd, numpy as np

ROOT = Path('/home/claude/capsis')
sys.path.insert(0, str(ROOT/'model'))
from capsis_model import trees
from capsis_model.schedules import PROVENANCE

BUILD = Path('/home/claude/spring-build')
CLEAN = BUILD/'clean'
RESIS_JSON = json.load(open('/home/claude/spring/resis_202720.json'))['courses']
OUT = BUILD/'features'; OUT.mkdir(exist_ok=True)

# Fixed physical room sizes (department room table). AUB room sizes don't change by term.
import re, zipfile as _zip, io as _io
_rooms = pd.read_csv(_io.BytesIO(_zip.ZipFile(ROOT/'last_final_data/other data/resis source tables.zip').read('rooms.csv')), dtype=str)
PHYS = dict(zip(_rooms.room, pd.to_numeric(_rooms.capacity, errors='coerce')))
BLD = {"Ray Irani Oxy Eng'g Complex":'IOEC','Bechtel Engineering Building':'BECHTA',
       'Munib &Angela Masri Complex':'MAMC','CCC Science Research Blg.(SRB)':'SRB',
       'Dar AlHandasah Shair&P Arch B.':'ARCH','Raymond Ghosn Building':'RGB',
       'Annex':'ANNEX','Van Dyck Hall':'VANDYK'}
def physical_size(loc):
    if not loc or loc.strip().upper() == 'TBA': return np.nan
    m = re.match(r'^(.*?)\s+([A-Za-z]?\d+[A-Za-z-]*|ELH)$', loc.strip())
    if not m: return np.nan
    code = BLD.get(m.group(1).strip())
    if not code: return np.nan
    room = re.sub(r'^M(?=\d)', '', m.group(2))  # MAMC 'M207' -> '207'
    return PHYS.get(f'{code} {room}', np.nan)

# ---- Spring RESIS section + meeting rows (room_capacity = actual physical room size) ----
sec_rows, meet_rows = [], []
n_phys, n_sec = 0, 0
for crn, v in RESIS_JSON.items():
    if str(v.get('subject','')).upper() != 'EECE':
        continue
    cap = v.get('seats',{}).get('capacity'); enr = v.get('seats',{}).get('reserved')
    course = f"EECE {v['num']}"
    sessions = v.get('sessions',[]) or []
    sizes = [physical_size(s.get('location')) for s in sessions]
    tightest = np.nanmin([s for s in sizes if pd.notna(s)]) if any(pd.notna(s) for s in sizes) else cap
    n_sec += 1; n_phys += any(pd.notna(s) for s in sizes)
    sec_rows.append({'semester':'Spring 2026-2027','term_code':'202720','crn':crn,'course':course,
        'section':v.get('section'),'title':v.get('title'),'enrolled':enr,'public_limit':cap,
        'extra_seats_given_historical':'0','capacity_requests':'','tightest_room':'',
        'tightest_room_capacity':tightest,'tightest_room_enrolled':enr,'seats_left_physical':'',
        'sharing_group_ids':'','shared_with_crns':'','flags':''})
    for s in sessions:
        room = s.get('location') or ''
        if room.strip().upper()=='TBA': room=''
        rc = physical_size(s.get('location'))
        meet_rows.append({'semester':'Spring 2026-2027','term_code':'202720','crn':crn,'course':course,
            'section':v.get('section'),'meeting_type':s.get('type'),'days':s.get('days'),
            'time':f"{s.get('start')}-{s.get('end')}",'start_24':s.get('start'),'end_24':s.get('end'),
            'room':room,'room_capacity':(rc if pd.notna(rc) else cap),
            'room_capacity_status':('physical' if pd.notna(rc) else 'fallback_public_limit'),
            'sharing_group_id':'','group_crns':crn,'group_enrolled':enr,'seats_left_in_room':''})
spring_sec = pd.DataFrame(sec_rows); spring_meet = pd.DataFrame(meet_rows)
print(f'Spring RESIS section rows: {len(spring_sec)} | meeting rows: {len(spring_meet)} | sections with a physical room size: {n_phys}/{n_sec}')

with tempfile.TemporaryDirectory(prefix='spring-feat-') as temp:
    temp = Path(temp)
    resis = temp/'resis'; resis.mkdir()
    sched = temp/'schedules'; sched.mkdir()
    # Fall RESIS tables + appended Spring rows
    with zipfile.ZipFile(ROOT/'last_final_data/other data/resis source tables.zip') as z:
        for name in ('sections.csv','meetings.csv','sharing_groups.csv','rooms.csv','course_sections_by_semester.csv'):
            (resis/name).write_bytes(z.read(name))
    base_sec = pd.read_csv(resis/'sections.csv', dtype=str)
    pd.concat([base_sec, spring_sec.reindex(columns=base_sec.columns)], ignore_index=True).to_csv(resis/'sections.csv', index=False)
    base_meet = pd.read_csv(resis/'meetings.csv', dtype=str)
    pd.concat([base_meet, spring_meet.reindex(columns=base_meet.columns)], ignore_index=True).to_csv(resis/'meetings.csv', index=False)
    # student-timetable copies from the Spring enrollments
    enr = pd.read_csv(CLEAN/'enrollments.csv', dtype=str)
    enr_m = pd.read_csv(CLEAN/'enrollment_meetings.csv', dtype=str)
    s = enr[['term_code','student','crn','course']].copy(); s['schedule_provenance']=PROVENANCE
    s.to_csv(sched/'schedules_without_granted_sections.csv', index=False)
    m = enr_m[['term_code','student','crn','course','days','start_minute','end_minute']].copy()
    m['schedule_provenance']=PROVENANCE
    m.to_csv(sched/'meetings_without_granted_sections.csv', index=False)

    # Spring is mid-registration: most requests have no final outcome yet, and the pipeline
    # keeps only decided requests. Work on a copy of the clean tables where every request is
    # given a placeholder decided outcome so inputs are built for all 398; keep the real
    # (partial) outcomes for reference. Inputs are request-time and do not depend on outcome.
    cleandir = temp/'clean'; shutil.copytree(CLEAN, cleandir)
    # Drop 3 bad-CRN requests; treat the blank-CRN requests as any-section (joker).
    BAD = {'202720-0071', '202720-0197', '202720-0252'}
    rq = pd.read_csv(cleandir/'requests.csv', dtype=str)
    blank = set(rq.loc[rq['requested_crn'].isna() |
                       rq['requested_crn'].astype(str).str.strip().isin(['', 'nan', 'None']),
                       'request_id']) - BAD
    rq = rq[~rq['request_id'].isin(BAD)]; rq.to_csv(cleandir/'requests.csv', index=False)
    dec = pd.read_csv(cleandir/'decisions.csv', dtype=str)
    dec = dec[~dec['request_id'].isin(BAD)]
    recorded = dec.drop_duplicates('request_id').set_index('request_id')['outcome']
    # any-section (blank-CRN) -> 'rejected' so the frame keeps them with no requested section;
    # all others -> placeholder 'placed_requested'. Inputs ignore the label.
    dec['outcome'] = dec['request_id'].map(lambda r: 'rejected' if r in blank else 'placed_requested')
    dec['train_default'] = 'True'
    dec.to_csv(cleandir/'decisions.csv', index=False)
    # Mark each request's requested section as the positive so pending requests aren't dropped
    # as "no usable label"; blank-CRN requests have none and ride the rejected branch instead.
    opt = pd.read_csv(cleandir/'options.csv', dtype=str)
    opt = opt[~opt['request_id'].isin(BAD)]
    opt['label'] = (opt['is_requested_section'].astype(str) == 'True').map({True: '1.0', False: '0.0'})
    opt.to_csv(cleandir/'options.csv', index=False)
    print('blank-CRN (any-section) kept:', len(blank), '| bad-CRN dropped:', len(BAD))

    frame, decisions = trees.load_frame(str(cleandir), str(resis), str(sched), department=True, terms=[202720])
    table = trees.request_table(frame, decisions, terms=[202720])
    table['recorded_outcome'] = recorded.reindex(table.index)

BASE7 = ['major','class_level','submit_rank','course_total_requests_per_seat',
         'asked_fill_rank','asked_room_seats_left_at_open','course_unmet_room']
print('\nrequest_table rows:', len(table))
have = [c for c in BASE7 if c in table.columns]
print('base inputs present:', have)
cov = table[have].notna().mean().round(3).to_dict()
print('non-null coverage:', cov)
table.to_csv(OUT/'spring_request_table.csv')
print('\nwrote', OUT/'spring_request_table.csv')
print(table[have].head(5).to_string())

"""Convert the RESIS Spring 202720 JSON into a section-schedule workbook in the
same layout build_sections expects (header on row 4), EECE sections only.

RESIS gives the public seat limit (seats.capacity) and meeting times/rooms, but
no physical room size, so 'Actual room' is set to the published limit as a
conservative stand-in (room space = published seats). Flagged for the user.
"""
import json, re
from pathlib import Path
import pandas as pd

SRC = Path('/home/claude/spring/resis_202720.json')
OUT = Path('/home/claude/spring-build/Spring 202720 Schedule.xlsx')

data = json.load(open(SRC))['courses']
rows = []
n_eece = 0
for crn, v in data.items():
    if str(v.get('subject', '')).upper() != 'EECE':
        continue
    n_eece += 1
    course = f"EECE {v['num']}"
    cap = v.get('seats', {}).get('capacity')
    enrol = v.get('seats', {}).get('reserved')
    sessions = v.get('sessions', []) or [{}]
    for i, s in enumerate(sessions):
        days = s.get('days') or ''
        t = ''
        if s.get('start') and s.get('end'):
            t = f"{s['start']}-{s['end']}"
        room = s.get('location') or ''
        if room.strip().upper() == 'TBA':
            room = ''
        rows.append({
            'CRNs': crn,
            'Course #': course,                 # same CRN repeated -> extra meeting rows
            'Title': v.get('title'),
            'Cr.': '',
            'Sec.': v.get('section'),
            'Days': days,                        # unnamed-position column just before Time
            'Time': t,
            'Room': room,
            'Minimum Cap': cap if i == 0 else '',      # capacity only on the main (first) row
            'Enrollement': enrol if i == 0 else '',    # post-decision diagnostic only
            'Actual room': cap if i == 0 else '',      # room-size stand-in = published limit
            'Instructor': s.get('instructor') or '',
        })

df = pd.DataFrame(rows, columns=['CRNs','Course #','Title','Cr.','Sec.','Days','Time',
                                 'Room','Minimum Cap','Enrollement','Actual room','Instructor'])
# build_sections reads header at row index 3 -> write 3 spacer rows above the header
with pd.ExcelWriter(OUT, engine='openpyxl') as xl:
    df.to_excel(xl, sheet_name='202720', startrow=3, index=False)
print(f"EECE sections: {n_eece} | schedule rows (sessions): {len(df)}")
print(f"wrote {OUT}")
print(df.head(6).to_string(index=False))

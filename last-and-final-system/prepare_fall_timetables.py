"""Convert the organized Fall timetable reference to machine-readable tables.

Only a local output directory is written. The reference has already had the
identified departmental grants removed. Unknown meeting times remain unknown.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ENTRY = re.compile(r'^(.+?) \(CRN (\d{5})\) \[(.+)\]$')
MEETING = re.compile(r'^([MTWRFSU]+) (\d{2}):(\d{2})-(\d{2}):(\d{2})$')


def prepare(reference, no_fixed):
    required = {'Term code', 'Request ID', 'Student pseudonym',
                'Timetable without identified granted sections'}
    if not required.issubset(reference.columns) or not reference['Request ID'].is_unique:
        raise ValueError('Invalid timetable reference columns or duplicate request')
    if set(reference['Term code']) != {'202710'}:
        raise ValueError('Timetable contains an unexpected semester')
    if (reference.groupby('Student pseudonym')['Timetable without identified granted sections']
            .nunique().gt(1).any()):
        raise ValueError('The same student has conflicting timetables')
    confirmed = set(zip(no_fixed.term_code, no_fixed.course, no_fixed.crn))
    if not no_fixed.meeting_mode.eq('online_no_fixed_meeting').all() or not no_fixed.evidence.eq('user_confirmed').all():
        raise ValueError('Unexpected no-fixed-meeting evidence')
    enrollments, meetings = [], []
    for row in reference.drop_duplicates('Student pseudonym').to_dict('records'):
        student = row['Student pseudonym']
        if not student:
            raise ValueError('Missing student pseudonym')
        text = row['Timetable without identified granted sections']
        if not text:
            raise ValueError('An empty timetable needs an explicit status')
        for entry in text.split(' | '):
            match = ENTRY.fullmatch(entry)
            if not match:
                raise ValueError('Unrecognized timetable entry')
            course, crn, description = match.groups()
            base = {'term_code': '202710', 'student': student, 'crn': crn, 'course': course}
            if description == 'no fixed meeting time (user confirmed)':
                if ('202710', course, crn) not in confirmed:
                    raise ValueError('A no-fixed-time entry lacks confirmed evidence')
                status = 'user_confirmed_no_fixed_meeting'
            elif description == 'meeting time unavailable':
                status = 'meeting time unavailable'
            else:
                status = 'timed'
                for piece in description.split('; '):
                    m = MEETING.fullmatch(piece)
                    if not m:
                        raise ValueError('Unrecognized meeting time')
                    days, sh, sm, eh, em = m.groups()
                    start, end = int(sh) * 60 + int(sm), int(eh) * 60 + int(em)
                    if int(sh) > 23 or int(eh) > 23 or int(sm) > 59 or int(em) > 59 or end <= start:
                        raise ValueError('Invalid meeting time')
                    meetings.append({**base, 'days': days, 'start_minute': start, 'end_minute': end})
            enrollments.append({**base, 'meeting_status': status})
    enrollments = pd.DataFrame(enrollments, columns=['term_code','student','crn','course','meeting_status'])
    meetings = pd.DataFrame(meetings, columns=['term_code','student','crn','course','days','start_minute','end_minute'])
    if enrollments.duplicated(['term_code','student','crn']).any():
        raise ValueError('Duplicate section in a student timetable')
    return enrollments, meetings


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference', type=Path, default=ROOT/'last_final_data/testing data timetables.csv')
    p.add_argument('--no-fixed', type=Path, default=Path(__file__).resolve().parent/'fall_no_fixed_meetings.csv')
    p.add_argument('--output', type=Path, required=True, help='A new local directory')
    args = p.parse_args()
    reference = pd.read_csv(args.reference, dtype=str, keep_default_na=False)
    no_fixed = pd.read_csv(args.no_fixed, dtype=str, keep_default_na=False)
    enrollments, meetings = prepare(reference, no_fixed)
    args.output.mkdir(parents=True, exist_ok=False)
    enrollments.to_csv(args.output/'fall_no_grants_enrollments.csv', index=False)
    meetings.to_csv(args.output/'fall_no_grants_meetings.csv', index=False)
    counts = meetings.groupby(['student','crn']).size().to_dict()
    checker_enrollments = enrollments.copy()
    checker_enrollments['timed_meetings'] = [counts.get((r.student, r.crn), 0)
                                               for r in enrollments.itertuples()]
    checker_enrollments['untimed_components'] = enrollments.meeting_status.eq('meeting time unavailable').astype(int)
    checker_enrollments.to_csv(args.output/'fall_user_request_time_enrollments.csv', index=False)
    meetings.to_csv(args.output/'fall_user_request_time_meetings.csv', index=False)
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    manifest = {'reference_sha256':digest(args.reference), 'no_fixed_sha256':digest(args.no_fixed),
                'outputs':{name:digest(args.output/name) for name in
                           ('fall_no_grants_enrollments.csv','fall_no_grants_meetings.csv',
                            'fall_user_request_time_enrollments.csv','fall_user_request_time_meetings.csv')}}
    (args.output/'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'Prepared {len(reference)} requests, {reference["Student pseudonym"].nunique()} students, '
          f'{len(enrollments)} retained sections and {len(meetings)} timed meetings.')


if __name__ == '__main__':
    main()


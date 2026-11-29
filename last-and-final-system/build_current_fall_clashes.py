"""Build Fall clash evidence from the current local run's verified inputs."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def overlaps(a, b):
    return any(x[0] == y[0] and max(x[1], y[1]) < min(x[2], y[2]) for x in a for y in b)


def build(root, run):
    root, run = Path(root).resolve(), Path(run).resolve()
    sys.path[:0] = [str(root/'last-and-final-system'/'replay_model'), str(root/'model')]
    from capsis_model.schedules import load_section_meetings, timed_meetings
    clean, resis, data, features = run/'sources/clean', run/'sources/resis', run/'last_final', run/'features'
    req = pd.read_csv(clean/'requests.csv', dtype=str, keep_default_na=False).set_index('request_id')
    en = pd.read_csv(data/'fall_user_request_time_enrollments.csv', dtype=str, keep_default_na=False)
    held = pd.read_csv(data/'fall_user_request_time_meetings.csv', dtype=str, keep_default_na=False)
    policy = root/'last-and-final-system/fall_no_fixed_meetings.csv'
    shutil.copyfile(policy, data/'fall_confirmed_no_fixed_meetings.csv')
    confirmed = pd.read_csv(policy, dtype=str, keep_default_na=False)
    if not confirmed.meeting_mode.eq('online_no_fixed_meeting').all() or not confirmed.evidence.eq('user_confirmed').all():
        raise ValueError('Invalid no-fixed-time policy')
    no_fixed = set(zip(confirmed.term_code, confirmed.course, confirmed.crn))
    section = load_section_meetings(clean, resis)
    section = section[section.term_code.eq('202710')]
    versions, source_versions = {}, {}
    for crn, rows in section.groupby('crn'):
        times, per_source, good = [], [], True
        for _, candidate in rows.groupby('meeting_source'):
            candidate = candidate.copy()
            candidate['meeting_evidence_issue'] = ''
            timed = timed_meetings(candidate)
            if timed is None:
                good = False
                break
            times.extend(timed)
            per_source.append(timed)
        if good:
            versions[crn] = list(dict.fromkeys(times))
            source_versions[crn] = per_source
    students = {student: rows for student, rows in en.groupby('student')}
    meetings = {(student, crn): timed_meetings(rows)
                for (student, crn), rows in held.groupby(['student','crn'])}
    strict = pd.read_csv(data/'fall_strict_option_clashes.csv', dtype={'request_id':str,'option_id':str})
    frame = pd.read_pickle(features/'fall_option_frame.pkl')
    opts = frame[~frame.is_new_section_option.astype(bool)][['request_id','option_id']].drop_duplicates()
    opts = opts.merge(strict, on=['request_id','option_id'], how='left', validate='one_to_one')
    evidence = []
    for r in opts.itertuples():
        row = req.loc[r.request_id]
        student = row.student
        status = 'strict_known' if pd.notna(r.clash_minutes) else 'unresolved'
        if status == 'unresolved' and r.option_id in versions and student in students:
            for entry in students[student].itertuples():
                if entry.course in {row.course, row.cross_listed_as}:
                    continue
                m = meetings.get((student, entry.crn))
                if m and all(overlaps(candidate, m) for candidate in source_versions[r.option_id]):
                    status = 'proven_overlap_all_observed_candidate_versions'
                    break
        if status == 'unresolved' and r.option_id in versions and student in students:
            others, ok = [], True
            for entry in students[student].itertuples():
                if entry.course in {row.course, row.cross_listed_as}:
                    continue
                # Only the exact user-confirmed course and section bypass time checks.
                if (entry.term_code, entry.course, entry.crn) in no_fixed and entry.meeting_status == 'user_confirmed_no_fixed_meeting':
                    continue
                if entry.meeting_status != 'timed' or entry.untimed_components != '0':
                    ok = False
                    break
                m = meetings.get((student, entry.crn))
                if m is None or (entry.crn in set(section.crn) and entry.crn not in versions):
                    ok = False
                    break
                others.extend(m)
                others.extend(versions.get(entry.crn, []))
            if ok and not overlaps(versions[r.option_id], others):
                status = 'proven_no_overlap_all_observed_versions'
        evidence.append({'request_id':r.request_id, 'option_id':r.option_id,
                         'strict_clash_minutes':r.clash_minutes, 'diagnostic_status':status})
    out = pd.DataFrame(evidence)
    out.to_csv(data/'fall_robust_clash_diagnostic.csv', index=False)
    names = ['sources/clean/requests.csv','sources/clean/meetings.csv','sources/resis/meetings.csv',
             'last_final/fall_user_request_time_enrollments.csv','last_final/fall_user_request_time_meetings.csv',
             'last_final/fall_strict_option_clashes.csv','last_final/fall_confirmed_no_fixed_meetings.csv',
             'features/fall_option_frame.pkl','last_final/fall_robust_clash_diagnostic.csv']
    hashes = {name:hashlib.sha256((run/name).read_bytes()).hexdigest() for name in names}
    (data/'fall_robust_clash_manifest.json').write_text(json.dumps(hashes, indent=2), encoding='utf-8')
    print(f'Checked meeting evidence for {len(out)} Fall candidate sections.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--run', type=Path, required=True)
    a = p.parse_args()
    build(a.root, a.run)


if __name__ == '__main__':
    main()


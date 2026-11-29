"""Audit whether the organized files support an exact Fall replay.

This reads only the branch's approved inputs and uses raw identifiers in memory
to match source forms. It does not print or export raw IDs or student mappings.
"""
import argparse
import hashlib
import io
import json
import sys
import tempfile
import zipfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
FALL_REQUEST_DIGEST = 'ae68f8ab7dd0a5fc9d2be6ba8be314c79d9b0d54d34153639022eedf46edd02c'
FALL_REQUEST_FIELDS = ('request_id','student','course','major','class_raw','class_code',
                       'requested_crn_raw','staff_added','start_time','completion_time')


def add_anchor(mapping, reverse, raw_student, pseudo):
    if raw_student in mapping and mapping[raw_student] != pseudo:
        raise ValueError('Contradictory source identity matches; stop and investigate')
    if pseudo in reverse and reverse[pseudo] != raw_student:
        raise ValueError('Contradictory pseudonymous identity matches; stop and investigate')
    mapping[raw_student] = pseudo
    reverse[pseudo] = raw_student


def inspect_branch(root):
    root = Path(root).resolve()
    sys.path.insert(0, str(root / 'pipeline'))
    from capsis_data.build import build_requests
    from capsis_data.terms import TERMS

    data = root / 'last_final_data'
    train = pd.read_csv(data / '34 input clean data.csv', dtype=str, keep_default_na=False)
    fall = pd.read_csv(data / 'testing data timetables.csv', dtype=str, keep_default_na=False)
    if (len(train) != 930 or train.student.nunique() != 470 or len(fall) != 188 or
            fall['Student pseudonym'].nunique() != 145):
        raise ValueError('Organized cohort sizes do not match the approved inputs')
    target = pd.concat([train[['request_id','student','course']],
        fall.rename(columns={'Request ID':'request_id','Student pseudonym':'student',
                             'Requested course':'course'})[['request_id','student','course']]], ignore_index=True)
    if not target.request_id.is_unique:
        raise ValueError('Duplicate target request ID')
    mapping, reverse, raw_terms = {}, {}, {}
    report = {'training_requests':len(train), 'training_students':int(train.student.nunique()),
              'fall_requests':len(fall), 'fall_students':int(fall['Student pseudonym'].nunique()),
              'timestamp_matched_requests_by_term':{}}
    with tempfile.TemporaryDirectory(prefix='capsis-input-audit-') as temp, zipfile.ZipFile(data/'real department data.zip') as archive:
        fall_timetable = pd.read_excel(io.BytesIO(archive.read('202710/Student timetable 202710.xlsx')),
                                       dtype=str).fillna('')
        for term_code in ('202520','202610','202620','202710'):
            folder = Path(temp) / term_code
            folder.mkdir()
            names = [n for n in archive.namelist() if n.startswith(term_code + '/') and
                     'registration' in n.lower() and n.endswith('.xlsx')]
            if len(names) != 2 or len({Path(n).name for n in names}) != 2:
                raise ValueError('Expected one course form and one lab form per term')
            for name in names:
                (folder / Path(name).name).write_bytes(archive.read(name))
            term = TERMS[term_code]
            forms = tuple(replace(f, file='*Labs*' if f.is_lab else '*courses*') for f in term.forms)
            raw = build_requests(replace(term, forms=forms), str(folder), lambda sid:'raw-' + sid, [])
            raw_terms[term_code] = raw
            expected = target[target.request_id.str.startswith(term_code)].set_index('request_id')
            count = 0
            for _, group in raw[raw.start_time.notna()].groupby('start_time', sort=False):
                possible = expected.loc[expected.index.intersection(group.request_id)]
                raw_counts = Counter(group.course)
                target_counts = Counter(possible.course)
                for row in group.itertuples():
                    if raw_counts[row.course] != 1 or target_counts[row.course] != 1:
                        continue
                    match = possible[possible.course.eq(row.course)].iloc[0]
                    add_anchor(mapping, reverse, row.student, match.student)
                    count += 1
            report['timestamp_matched_requests_by_term'][term_code] = count
    raw = raw_terms['202710'].copy()
    expected = target[target.request_id.str.startswith('202710')].copy()
    # Staff-entered requests are sorted after timestamped requests by this source
    # pipeline. Only use the course as an identity anchor if one source request
    # and one selected request remain for that course after known matches.
    staff = raw[raw.staff_added.astype(bool)].copy()
    if staff.start_time.notna().any() or raw[~raw.staff_added.astype(bool)].start_time.isna().any():
        raise ValueError('Cannot use the staff-request ordinal boundary safely')
    staff_ids = set(staff.request_id)
    target_staff = expected[expected.request_id.isin(staff_ids)]
    changed = True
    while changed:
        changed = False
        mapped_pairs = {(mapping[r.student], r.course) for r in staff.itertuples() if r.student in mapping}
        raw_missing = staff[~staff.student.isin(mapping)]
        target_missing = target_staff[[pair not in mapped_pairs for pair in zip(target_staff.student, target_staff.course)]]
        for course in sorted(set(raw_missing.course) & set(target_missing.course)):
            source_rows = raw_missing[raw_missing.course.eq(course)]
            target_rows = target_missing[target_missing.course.eq(course)]
            if len(source_rows) == len(target_rows) == 1:
                add_anchor(mapping, reverse, source_rows.iloc[0].student, target_rows.iloc[0].student)
                changed = True
    # Resolve remaining staff-entered records only with unique, matching evidence
    # from the anonymized Fall timetable and the original staff form. These
    # registrar aliases do not map SR/JR to an engineering year.
    class_aliases = {'PH':'PHD', 'PHD':'PHD', 'GR':'GR'}
    major_aliases = {'EECE':'ECE', 'ECE':'ECE', 'CMPS':'CS', 'CS':'CS'}
    timetable_profiles = {}
    for student, rows in fall_timetable.groupby('ID'):
        classes = set(rows.CLASS.astype(str)) - {''}
        majors = set(rows.MAJOR.astype(str)) - {''}
        if len(classes) == len(majors) == 1:
            timetable_profiles[student] = (next(iter(classes)).upper(), next(iter(majors)).upper())
    evidence_matches = []
    changed = True
    while changed:
        changed = False
        mapped_pairs = {(mapping[r.student], r.course) for r in staff.itertuples() if r.student in mapping}
        raw_missing = staff[~staff.student.isin(mapping)]
        target_missing = target_staff[[pair not in mapped_pairs for pair in zip(target_staff.student, target_staff.course)]]
        for row in target_missing.itertuples():
            profile = timetable_profiles.get(row.student)
            if not profile:
                continue
            same_course = raw_missing[raw_missing.course.eq(row.course)]
            class_value = class_aliases.get(profile[0])
            class_matches = same_course[same_course.class_code.astype(str).str.upper().eq(class_value)] if class_value else same_course.iloc[0:0]
            major_value = major_aliases.get(profile[1])
            major_matches = same_course[same_course.major.astype(str).str.upper().eq(major_value)] if major_value else same_course.iloc[0:0]
            matches = class_matches if len(class_matches) == 1 else major_matches
            if len(matches) == 1:
                add_anchor(mapping, reverse, matches.iloc[0].student, row.student)
                evidence_matches.append(row.request_id)
                changed = True
                break
    raw['mapped_student'] = raw.student.map(mapping).fillna('')
    candidates = raw[raw.mapped_student.ne('')].groupby(['mapped_student','course']).size().to_dict()
    counts = [candidates.get((r.student, r.course), 0) for r in expected.itertuples()]
    unresolved = expected.loc[[value != 1 for value in counts], 'request_id'].tolist()
    report['fall_exact_student_course_matches'] = sum(value == 1 for value in counts)
    report['fall_unresolved_request_ids'] = unresolved
    report['fall_matched_using_unique_timetable_class_or_major'] = evidence_matches
    if not unresolved:
        canonical = []
        for target_row in expected.sort_values('request_id').itertuples():
            source_row = raw[(raw.mapped_student == target_row.student) & (raw.course == target_row.course)].iloc[0]
            record = {}
            for field in FALL_REQUEST_FIELDS:
                value = getattr(target_row, field) if field in ('request_id', 'student') else source_row[field]
                record[field] = '' if pd.isna(value) else str(value)
            canonical.append(record)
        digest = hashlib.sha256(json.dumps(canonical, ensure_ascii=False, sort_keys=True,
                                           separators=(',', ':')).encode('utf-8')).hexdigest()
        report['matches_user_supplied_request_fingerprint'] = digest == FALL_REQUEST_DIGEST
        if digest != FALL_REQUEST_DIGEST:
            raise ValueError('Rebuilt Fall requests do not match the independently supplied request fingerprint')
    else:
        report['matches_user_supplied_request_fingerprint'] = False
    # These are historical course, section, meeting and room records, not
    # student-level records. Check the exact source archive before using it.
    archive_path = data / 'other data' / 'resis source tables.zip'
    expected_archive = '2416734808f1a8538608ea0e85c320ecf1aa18514dde7c90062b8474df05c007'
    archive_ok = archive_path.is_file() and hashlib.sha256(archive_path.read_bytes()).hexdigest() == expected_archive
    report['archived_meeting_and_shared_room_tables_on_branch'] = archive_ok
    # Input availability alone does not verify that the code executes.
    report['retrospective_replay_entrypoint_present'] = (
        root/'last-and-final-system'/'run_fall_replay_from_branch.py').is_file()
    # The approved training and test feature updates following preliminary
    # optimization still need to be built and validated.
    report['approved_final_feature_pipeline_complete'] = False
    return report, mapping


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='Repository root')
    args = parser.parse_args()
    report, _ = inspect_branch(args.root)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()


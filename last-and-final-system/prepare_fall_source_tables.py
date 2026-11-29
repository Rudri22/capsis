"""Build local Fall source tables from the organized department workbooks.

The input audit verifies all retained requests before any output is written.
Original student identifiers and the identity mapping stay in memory only.
The output is intermediate data for feature generation, not a replay result.
"""
import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from audit_branch_inputs import inspect_branch

ROOT = Path(__file__).resolve().parent.parent


def prepare(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.exists():
        raise ValueError('Choose a new output directory')
    audit, mapping = inspect_branch(root)
    if audit['fall_exact_student_course_matches'] != 188 or not audit['matches_user_supplied_request_fingerprint']:
        raise ValueError('Fall request identity audit failed')
    sys.path.insert(0, str(root/'pipeline'))
    from capsis_data.build import (build_sections, build_requests, build_enrollments,
                                   build_overrides, augment_sections)
    from capsis_data.labels import build_decisions, build_options
    from capsis_data.terms import TERMS
    data = root/'last_final_data'
    reference = pd.read_csv(data/'testing data timetables.csv', dtype=str, keep_default_na=False)
    targets = {(r['Student pseudonym'], r['Requested course']): r['Request ID']
               for r in reference.to_dict('records')}
    if len(targets) != len(reference):
        raise ValueError('More than one retained request has the same student and course')
    unmatched = {}
    def pseudonym(sid):
        key = 'raw-' + sid
        if key in mapping:
            return mapping[key]
        if key not in unmatched:
            unmatched[key] = f'U-{len(unmatched)+1:06d}'
        return unmatched[key]

    term = TERMS['202710']
    with tempfile.TemporaryDirectory(prefix='capsis-fall-source-') as temp:
        folder = Path(temp)/term.folder
        folder.mkdir()
        with zipfile.ZipFile(data/'real department data.zip') as archive:
            names = [n for n in archive.namelist() if n.startswith('202710/') and n.endswith('.xlsx')]
            if len({Path(n).name for n in names}) != len(names):
                raise ValueError('Conflicting workbook names')
            for name in names:
                (folder/Path(name).name).write_bytes(archive.read(name))
        issues = []
        sections, meetings = build_sections(term, str(folder), issues)
        requests = build_requests(term, str(folder), pseudonym, issues)
        enrollments, enrollment_meetings, schedule_students = build_enrollments(term, str(folder), pseudonym)
        overrides = build_overrides(term, str(folder), pseudonym)
        sections, meetings = augment_sections(sections, meetings, requests, overrides,
                                               enrollments, enrollment_meetings, term, issues)
        decisions = build_decisions(requests, sections, enrollments, overrides,
                                    schedule_students, term.crn_aliases)
        # IDs for the selected cohort are fixed by the independently checked
        # reference. IDs of the remaining records are internal placeholders.
        selected = requests.apply(lambda r: targets.get((r.student, r.course)), axis=1)
        if selected.notna().sum() != len(reference) or not selected.dropna().is_unique:
            raise ValueError('Selected requests could not be matched uniquely')
        free = iter(sorted(set(requests.request_id)-set(selected.dropna())))
        new_ids = [value if pd.notna(value) else next(free) for value in selected]
        id_map = dict(zip(requests.request_id, new_ids))
        requests['request_id'] = requests.request_id.map(id_map)
        decisions['request_id'] = decisions.request_id.map(id_map)
        if not requests.request_id.is_unique or not decisions.request_id.is_unique:
            raise ValueError('Request IDs are not unique')
        # This column records a different semester's section renumberings;
        # Fall has no such aliases. The original response remains in
        # requested_crn_raw when a confirmed correction is applied below.
        requests['requested_crn_as_submitted'] = None
        corrections = pd.read_csv(data/'other data'/'request corrections.csv', dtype=str, keep_default_na=False)
        if corrections.duplicated(['request_id','field']).any():
            raise ValueError('Conflicting corrections')
        for change in corrections.to_dict('records'):
            mask = requests.request_id.eq(change['request_id'])
            if mask.sum() != 1 or change['field'] != 'requested_crn':
                raise ValueError('Unknown or unsupported correction')
            row = requests.loc[mask].iloc[0]
            original = '' if pd.isna(row.requested_crn) else str(row.requested_crn)
            if row.term_code != change['term_code'] or row.course != change['course'] or original != change['original_value']:
                raise ValueError('Correction does not match original form')
            value = change['corrected_value']
            if not sections.term_code.eq(change['term_code']).mul(sections.course.eq(change['course'])).mul(sections.crn.eq(value)).any():
                raise ValueError('Corrected CRN is not a section of this course')
            requests.loc[mask, 'requested_crn'] = value
            # Relabel the same recorded placement relative to the confirmed
            # intended request; retain the actual placed CRN unchanged.
            dmask = decisions.request_id.eq(change['request_id'])
            drow = decisions.loc[dmask].iloc[0]
            if str(drow.placed_crn) == value and str(drow.outcome).startswith('placed'):
                decisions.loc[dmask, 'outcome'] = 'placed_requested'
        options = build_options(requests, decisions, sections, meetings, enrollment_meetings)
        decisions = requests[['request_id','term_code','academic_year','term_type','student',
                              'course','requested_crn','error_type']].merge(decisions, on='request_id', validate='one_to_one')
        requests = requests.drop(columns=['staff_texts'])
        tables = dict(sections=sections, meetings=meetings, requests=requests, enrollments=enrollments,
                      enrollment_meetings=enrollment_meetings, overrides=overrides,
                      decisions=decisions, options=options)
    output.mkdir(parents=True, exist_ok=False)
    for name, table in tables.items():
        table.to_csv(output/f'{name}.csv', index=False)
    digest = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
    manifest = {'inputs': {str(p.relative_to(root)):digest(p) for p in [
        data/'real department data.zip', data/'testing data timetables.csv',
        data/'34 input clean data.csv', data/'other data'/'request corrections.csv']},
        'outputs': {f'{name}.csv':digest(output/f'{name}.csv') for name in tables}}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'Prepared {len(reference)} checked Fall requests; {len(corrections)} confirmed corrections applied.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.root, args.output)


if __name__ == '__main__':
    main()


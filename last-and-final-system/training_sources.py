"""Reconcile organized training records without exporting the identity mapping.

An empty timetable is never an identity fingerprint. Ambiguous identities are
not assigned: an approved request can still be checked using its known course
and inputs, with source-only fields explicitly unavailable.
"""
from dataclasses import replace
from pathlib import Path
import re
import sys
import tempfile
import zipfile

import pandas as pd

from audit_branch_inputs import inspect_branch, add_anchor

TERMS_USED = ('202520', '202610', '202620')


def reconcile_schedule_matches(target, source, retained, reconstructed, mapping):
    """Add only unique nonempty exact schedule/course matches in both directions."""
    reverse = {value: key for key, value in mapping.items()}
    added = []
    while True:
        edges = []
        for row in target.itertuples():
            if row.student in reverse:
                continue
            signature = retained.get(row.student, frozenset())
            if not signature:
                continue
            # Compare against all source students, including already mapped ones.
            candidates = source[source.course.eq(row.course)]
            candidates = candidates[candidates.student.map(
                lambda sid: reconstructed.get(sid) == signature)]
            candidates = candidates.student.drop_duplicates().tolist()
            if len(candidates) == 1 and candidates[0] not in mapping:
                edges.append((candidates[0], row.student, row.request_id))
        accepted = [(raw, pseudo, rid) for raw, pseudo, rid in edges
                    if len({p for r, p, _ in edges if r == raw}) == 1
                    and len({r for r, p, _ in edges if p == pseudo}) == 1]
        if not accepted:
            break
        for raw, pseudo, rid in accepted:
            add_anchor(mapping, reverse, raw, pseudo)
            added.append(rid)
    return added


def load_training_sources(root):
    root = Path(root).resolve()
    sys.path.insert(0, str(root/'pipeline'))
    from capsis_data.build import (build_requests, build_sections, build_enrollments,
                                   build_overrides, augment_sections)
    from capsis_data.labels import build_decisions
    from capsis_data.terms import TERMS
    _, mapping = inspect_branch(root)
    target = pd.read_csv(root/'last_final_data/34 input clean data.csv', dtype=str,
                         keep_default_na=False)
    timetable = pd.read_csv(root/'last_final_data/training data time tables.csv',
                            dtype=str, keep_default_na=False)
    if (len(timetable) != 930 or not timetable['Request ID'].is_unique or
            set(timetable['Request ID']) != set(target.request_id)):
        raise ValueError('Training timetable cohort differs from the approved requests')
    for row in target.itertuples():
        tt = timetable[timetable['Request ID'].eq(row.request_id)].iloc[0]
        if (tt['Student pseudonym'], tt['Requested course'], tt['Term code']) != (
                row.student, row.course, row.term_code):
            raise ValueError('Training timetable identity/course/term mismatch')
    profiles = {}
    for (term, student), group in timetable.groupby(['Term code','Student pseudonym']):
        texts = group['Timetable without identified granted sections']
        if texts.nunique() != 1:
            raise ValueError('Conflicting training timetables for one student')
        profiles[(term, student)] = frozenset(re.findall(r'CRN (\d{5})', texts.iloc[0]))
    tables, report = {}, {}
    with tempfile.TemporaryDirectory(prefix='capsis-training-source-') as temp, zipfile.ZipFile(
            root/'last_final_data/real department data.zip') as archive:
        for code in TERMS_USED:
            folder = Path(temp)/code
            folder.mkdir()
            for name in archive.namelist():
                if name.startswith(code+'/') and name.endswith('.xlsx'):
                    (folder/Path(name).name).write_bytes(archive.read(name))
            config = TERMS[code]
            forms = tuple(replace(f, file='*Labs*' if f.is_lab else '*courses*') for f in config.forms)
            config = replace(config, forms=forms, student_schedule='Student*.xlsx',
                             schedule='Schedule*.xlsx' if code == '202520' else config.schedule,
                             overrides='Overrides*.xlsx')
            raw = build_requests(config, str(folder), lambda sid: 'raw-'+sid, [])
            if config.crn_aliases:
                raw['requested_crn_as_submitted'] = raw.requested_crn
                raw['requested_crn'] = raw.requested_crn.map(lambda c:config.crn_aliases.get(c,c))
            sections, meetings = build_sections(config, str(folder), [])
            enrollments, em, students = build_enrollments(config, str(folder), lambda sid: 'raw-'+sid)
            overrides = build_overrides(config, str(folder), lambda sid: 'raw-'+sid)
            sections, meetings = augment_sections(sections, meetings, raw, overrides,
                                                  enrollments, em, config, [])
            decisions = build_decisions(raw, sections, enrollments, overrides, students, config.crn_aliases)
            placed = decisions.merge(raw[['request_id','student']], on='request_id', validate='one_to_one')
            grants = placed[placed.outcome.str.startswith('placed')].groupby('student').placed_crn.apply(set).to_dict()
            reconstructed = {sid: frozenset(g.crn)-grants.get(sid,set())
                             for sid,g in enrollments.groupby('student')}
            reference = target[target.term_code.eq(code)]
            initial_pairs = {(mapping.get(r.student),r.course) for r in raw.itertuples()}
            initial_missing = [r.request_id for r in reference.itertuples()
                               if (r.student,r.course) not in initial_pairs]
            added = reconcile_schedule_matches(reference, raw,
                {sid:sig for (term,sid),sig in profiles.items() if term == code}, reconstructed, mapping)
            tables[code] = dict(requests=raw, sections=sections, meetings=meetings,
                enrollments=enrollments, enrollment_meetings=em, overrides=overrides,
                decisions=decisions)
            report[code] = {'initial_unresolved':initial_missing,
                            'exact_reconstructed_schedule_matches':added}
        # A staff record is linked by profile only if it is unique among all
        # staff records of that course, and unique among the remaining targets.
        # This deliberately leaves the two indistinguishable MECH records open.
        reverse = {value:key for key,value in mapping.items()}
        for code, t in tables.items():
            raw = t['requests']
            reference = target[target.term_code.eq(code)]
            staff = raw[raw.start_time.isna() & raw.completion_time.isna()]
            if staff.empty:
                report[code]['unique_staff_profile_matches'] = []
                continue
            staff_boundary = min(int(x.rsplit('-',1)[1]) for x in staff.request_id)
            profile_added = []
            missing = reference[~reference.student.isin(reverse)]
            for row in missing.itertuples():
                if int(row.request_id.rsplit('-',1)[1]) < staff_boundary:
                    continue
                candidates = staff[staff.course.eq(row.course) & staff.major.eq(row.major)]
                competitors = missing[missing.course.eq(row.course) & missing.major.eq(row.major)]
                # A missing class cannot establish equality with a known class.
                candidates = candidates[candidates.class_level.map(
                    lambda x: pd.notna(x) and str(float(x)) == str(float(row.class_level)))] if row.class_level else candidates.iloc[0:0]
                if len(candidates) == len(competitors) == 1:
                    sid = candidates.iloc[0].student
                    if sid not in mapping:
                        add_anchor(mapping, reverse, sid, row.student)
                        profile_added.append(row.request_id)
            report[code]['unique_staff_profile_matches'] = profile_added
        # Export only pseudonyms; unrelated source students get local placeholders.
        unmapped = {}
        def pseudo(sid):
            if sid in mapping:
                return mapping[sid]
            if sid not in unmapped:
                unmapped[sid] = f'U-TRAIN-{len(unmapped)+1:06d}'
            return unmapped[sid]
        for code,t in tables.items():
            raw = t['requests']
            raw['student'] = raw.student.map(pseudo)
            reference = target[target.term_code.eq(code)]
            pairs = {(r.student,r.course):r.request_id for r in reference.itertuples()}
            if len(pairs) != len(reference):
                raise ValueError('Duplicate selected student/course request')
            mapped_ids = [pairs.get((r.student,r.course), 'UNSELECTED-'+r.request_id)
                          for r in raw.itertuples()]
            ids = dict(zip(raw.request_id,mapped_ids))
            raw['request_id'] = raw.request_id.map(ids)
            if not raw.request_id.is_unique:
                raise ValueError('Source matched to more than one selected request')
            unresolved = reference[~reference.request_id.isin(raw.request_id)]
            report[code]['unresolved_request_ids'] = unresolved.request_id.tolist()
            # No source identity, CRN, timestamps, notes, or override history is
            # inferred for these records. Only approved form-level fields travel.
            fallback = []
            for row in unresolved.itertuples():
                fallback.append(dict(request_id=row.request_id, student=row.student,
                    term_code=code, academic_year=TERMS[code].academic_year,
                    term_type=TERMS[code].term_type, course=row.course,
                    major=None if row.major in ('','NA') else row.major,
                    class_level=float(row.class_level) if row.class_level else None,
                    class_code='E'+str(int(float(row.class_level))) if row.class_level else None,
                    has_petition=row.has_petition.lower() in ('true','1'),
                    requested_crn=None, start_time=pd.NaT, completion_time=pd.NaT,
                    source_identity_status='unresolved; approved reference only'))
            raw['source_identity_status'] = 'matched to organized source'
            if fallback:
                raw = pd.concat([raw,pd.DataFrame(fallback)],ignore_index=True)
            t['requests'] = raw.drop(columns=['staff_texts'],errors='ignore')
            for name in ('enrollments','enrollment_meetings','overrides'):
                t[name]['student'] = t[name].student.map(pseudo)
            # Options are enumerated from listed source sections. Outcome labels
            # are retained for historical provenance, never passed to the checker.
            t['decisions']['request_id'] = t['decisions'].request_id.map(ids)
    return tables, report

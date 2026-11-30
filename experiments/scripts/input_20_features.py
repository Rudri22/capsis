"""EXPERIMENT: Karen's revised course-aware inputs (30 November 2026).

Changes from the first course-aware build, as instructed by Karen:
  1. Estimated openings come from RESIS (enrolled - published limit, per
     section, summed per course and semester) compared with the department's
     used capacity overrides for the same course and semester. The larger of
     the two is the input; both raw numbers are kept for verification.
  2. Joker = explicit "all sections" request, any-section wording in the
     student's or department's note, or no valid section preference.
  3. Other requests for the same requested CRN (jokers excluded).
  4. REMOVED (same physical section count).
  5. Known higher-priority competitors: E4 first, then earlier submission.
     Timetable clashes are ignored (the student decides to drop the other class).
  6. Unresolved priority comparisons: only missing class level or a
     missing/equal submission time. Clash evidence is never a reason.
  7. Other jokers in the course, now including requests with no valid
     section preference (which replaces the old feature 8).
  8. REMOVED (unknown-preference count, folded into jokers).
  9. Alternative sections with no hard failure and no meeting overlap with
     the student's OTHER courses. Overlaps with sections of the requested
     course itself are ignored.

Reference department categories are never read here.
"""
import _paths
import io
import re
import zipfile

import numpy as np
import pandas as pd

from course_identity import course_key, section_key
from request_class_evidence import resolve_class_level

CAPACITY_OVERRIDE_CODES = {'EA_CAP', 'EM_CAP'}
EXPLICIT_JOKER = re.compile(r'all\s+sec(?:tions?)?\.?', re.I)

FEATURES = {
    'estimated_openings': dict(number=1,
        label='Estimated extra seats opened in the course this semester',
        source='max(RESIS extra seats, used capacity overrides). RESIS extra seats = sum over the course sections of max(0, enrolled - published limit) from Rudy\'s RESIS archive. Overrides = distinct students with a used EA_CAP/EM_CAP override in that course and semester. EECE 503P/798S counted together.',
        unknown='Missing when the course has no RESIS row and no override record.'),
    'joker': dict(number=2,
        label='Student accepts any section (joker)',
        source='1 if the request says "all sections", the student or department note uses any-section wording, or the request has no valid section preference. Otherwise 0.',
        unknown='Missing only for the two training requests whose source identity is unresolved.'),
    'requested_crn_requests': dict(number=3,
        label='Other requests for the same requested CRN',
        source='Other same-term requests for this registration course that name this exact CRN. Jokers are not counted.',
        unknown='Missing when this request is a joker or names more than one CRN.'),
    'higher_priority_competitors': dict(number=5,
        label='Competitors for the same section known to come first',
        source='Other non-joker requests for the same physical section that are E4 when this student is not, or have the same E4 status and submitted earlier. Clashes ignored.',
        unknown='Missing for jokers and multi-CRN requests; unresolved comparisons are counted in feature 6.'),
    'unresolved_priority_competitors': dict(number=6,
        label='Competitors whose order cannot be established',
        source='Same competitors as feature 5 whose class level is unknown (either side) or whose submission time is missing or identical.',
        unknown='Missing for jokers and multi-CRN requests.'),
    'other_course_jokers': dict(number=7,
        label='Other jokers in the same course',
        source='Other same-term requests for the same physical course that are jokers under feature 2.',
        unknown='Never missing.'),
    'clash_free_alternatives': dict(number=9,
        label='Alternative sections that fit the student\'s other courses',
        source='Distinct physical sections other than the requested one (all sections for a joker) with no hard failure in the preliminary checks and no meeting overlap with the student\'s timetable entries for other courses. Overlaps with the requested course itself are ignored.',
        unknown='Missing when the request has no checked options. Sections with unknown meeting times are not counted as clashing.'),
}
EXTRA_INPUTS = list(FEATURES)


def text(value):
    return '' if pd.isna(value) else str(value).strip().removesuffix('.0')


# ----------------------------------------------------------------- feature 1
def openings_table(root, requests_by_term, overrides):
    """Per term and physical course: RESIS extra seats, capacity overrides, final value."""
    with zipfile.ZipFile(root/'last_final_data/other data/resis source tables.zip') as z:
        resis = pd.read_csv(io.BytesIO(z.read('sections.csv')), dtype={'term_code': str, 'crn': str})
    resis['extra'] = (resis.enrolled - resis.public_limit).clip(lower=0)
    resis['key'] = [course_key(t, c) for t, c in zip(resis.term_code, resis.course)]
    r = resis.groupby(['term_code', 'key']).agg(resis_sections=('crn', 'nunique'),
        resis_enrolled=('enrolled', 'sum'), resis_published_limit=('public_limit', 'sum'),
        resis_extra_seats=('extra', 'sum'))
    o = overrides[overrides.override_code.isin(CAPACITY_OVERRIDE_CODES) &
                  overrides.used.astype(str).str.lower().eq('true')].copy()
    o['key'] = [course_key(str(t), c) for t, c in zip(o.term_code, o.course)]
    o = o.groupby([o.term_code.astype(str), 'key']).student.nunique().rename('capacity_override_students')
    out = r.join(o, how='outer').reset_index().rename(columns={'key': 'course'})
    terms = set(requests_by_term)
    out = out[out.term_code.isin(terms)]
    out['estimated_openings'] = out[['resis_extra_seats', 'capacity_override_students']].max(axis=1)
    def verdict(row):
        a, b = row.resis_extra_seats, row.capacity_override_students
        if pd.isna(a): return 'override records only (no RESIS row)'
        if pd.isna(b): return 'RESIS only (no capacity override recorded)'
        if a == b: return 'agree'
        return 'overrides higher - used overrides' if b > a else 'RESIS higher - used RESIS'
    out['check'] = out.apply(verdict, axis=1)
    return out.sort_values(['term_code', 'course']).reset_index(drop=True)


# ----------------------------------------------------------------- timetable clashes
DAYS = 'MTWRFSU'
SLOT = re.compile(r'([MTWRFSU]+)\s+(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})')
ENTRY = re.compile(r'([A-Z]{2,5} \d{3}[A-Z]?) \(CRN (\d{5})\) \[([^\]]*)\]')


def slots(spec):
    out = []
    for days, h1, m1, h2, m2 in SLOT.findall(spec or ''):
        for d in days:
            out.append((d, int(h1)*60+int(m1), int(h2)*60+int(m2)))
    return out


def timetables(path, term_label='Term code'):
    table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding='utf-8-sig')
    out = {}
    for row in table.itertuples(index=False):
        rid, term = row[2], row[1]
        entries = [(course, crn, slots(spec)) for course, crn, spec in ENTRY.findall(row[8])]
        out[rid] = (term, entries)
    return out


def option_slots(meetings):
    out = {}
    for row in meetings.itertuples():
        if pd.isna(row.start_minute) or pd.isna(row.end_minute) or not isinstance(row.days, str):
            continue
        for d in row.days:
            if d in DAYS:
                out.setdefault((text(row.term_code), text(row.crn)), []).append((d, float(row.start_minute), float(row.end_minute)))
    return out


def overlaps(a, b):
    return any(x[0] == y[0] and x[1] < y[2] and y[1] < x[2] for x in a for y in b)


# ----------------------------------------------------------------- request facts
def identities(requests, inventory, notes):
    req = requests.copy()
    offered = {(text(t), str(c)): set(g.crn.map(text)) for (t, c), g in inventory.groupby(['term_code', 'course'])}
    out = {}
    for _, row in req.iterrows():
        rid, term, course = text(row.request_id), text(row.term_code), row.course
        available = offered.get((term, course), set())
        raw = text(row.requested_crn_raw)
        choices = (set(re.findall(r'(?<!\d)\d{5}(?!\d)', raw)) |
                   ({text(row.requested_crn)} if text(row.requested_crn) else set())) & available
        unresolved = text(row.get('source_identity_status', '')).startswith('unresolved')
        note = notes.loc[rid] if rid in notes.index else None
        reasons = []
        if EXPLICIT_JOKER.fullmatch(raw): reasons.append('request says all sections')
        if note is not None and note.joker_in_student_note: reasons.append('student note')
        if note is not None and (note.joker_in_department_note or note.joker_in_crn_cell): reasons.append('department note')
        if not choices: reasons.append('no valid section preference')
        joker = None if unresolved else bool(reasons)
        level, level_source = resolve_class_level(row, req)
        if rid == '202710-0235':  # existing user-approved assumption
            level, level_source = 'E4', 'user_assumed_E4'
        out[rid] = dict(term=term, course=course, physical_course=course_key(term, course),
            student=text(row.student), choices=choices,
            physical_choices={section_key(term, c) for c in choices}, joker=joker,
            joker_reasons='; '.join(reasons), level=level,
            time=pd.to_datetime(row.completion_time, errors='coerce'))
    return out


def order(other, own):
    """True if other comes first, False if after, None if it cannot be established."""
    if other['level'] is None or own['level'] is None:
        return None
    a, b = other['level'] == 'E4', own['level'] == 'E4'
    if a != b:
        return a
    if pd.isna(other['time']) or pd.isna(own['time']) or other['time'] == own['time']:
        return None
    return bool(other['time'] < own['time'])


def build(table, requests, inventory, candidates, checks, meetings, timetable, openings, notes):
    if not table.index.is_unique:
        raise ValueError('Unique target requests required')
    facts = identities(requests, inventory, notes)
    if not set(table.index) <= set(facts):
        raise ValueError('Every target needs a source request row')
    fails = {}
    for row in checks:
        key = (str(row['request_id']), str(row['option_id']))
        if key in fails:
            raise ValueError('Duplicate preliminary check')
        fails[key] = any(r['status'] == 'FAIL' for r in row['rules'])
    options = candidates.groupby('request_id').option_id.apply(lambda x: set(x.map(text))).to_dict()
    times = option_slots(meetings)
    opening = openings.set_index(['term_code', 'course']).estimated_openings.to_dict()
    out = pd.DataFrame(np.nan, index=table.index, columns=EXTRA_INPUTS)
    audit = []
    for rid in table.index:
        own = facts[rid]
        if text(table.at[rid, 'term_code']) != own['term'] or table.at[rid, 'course'] != own['course']:
            raise ValueError('Source/target identity mismatch')
        peers = [(i, f) for i, f in facts.items() if i != rid and
                 (f['term'], f['physical_course']) == (own['term'], own['physical_course'])]
        out.at[rid, 'estimated_openings'] = opening.get((own['term'], own['physical_course']), np.nan)
        out.at[rid, 'joker'] = np.nan if own['joker'] is None else float(own['joker'])
        out.at[rid, 'other_course_jokers'] = sum(f['joker'] is True for _, f in peers)
        requested_physical = None
        ahead, unresolved = [], []
        if own['joker'] is False and len(own['choices']) == 1:
            crn = next(iter(own['choices']))
            requested_physical = section_key(own['term'], crn)
            out.at[rid, 'requested_crn_requests'] = sum(f['course'] == own['course'] and crn in f['choices']
                                                        and f['joker'] is False for _, f in peers)
            for pid, peer in peers:
                if peer['joker'] is False and requested_physical in peer['physical_choices']:
                    o = order(peer, own)
                    if o is None: unresolved.append(pid)
                    elif o: ahead.append(pid)
            out.at[rid, 'higher_priority_competitors'] = len(ahead)
            out.at[rid, 'unresolved_priority_competitors'] = len(unresolved)
        offered = options.get(rid, set())
        fitting, clashing, unknown_time = set(), set(), set()
        if offered and all((rid, c) in fails for c in offered):
            _, entries = timetable.get(rid, (None, []))
            others = [s for course, crn, s in entries
                      if course_key(own['term'], course) != own['physical_course']]
            for c in offered:
                physical = section_key(own['term'], c)
                if physical == requested_physical or fails[rid, c]:
                    continue
                mine = times.get((own['term'], c))
                if not mine:
                    unknown_time.add(physical); fitting.add(physical)
                elif any(overlaps(mine, s) for s in others):
                    clashing.add(physical)
                else:
                    fitting.add(physical)
            out.at[rid, 'clash_free_alternatives'] = len(fitting)
        audit.append(dict(request_id=rid, joker_reasons=own['joker_reasons'],
            requested_crns=' '.join(sorted(own['choices'])),
            competitors_ahead=' '.join(sorted(ahead)), competitors_unresolved=' '.join(sorted(unresolved)),
            alternatives_fitting=len(fitting), alternatives_clashing_other_courses=len(clashing),
            alternatives_with_unknown_meeting_time=len(unknown_time),
            timetable_available=rid in timetable))
    return out, pd.DataFrame(audit).set_index('request_id')

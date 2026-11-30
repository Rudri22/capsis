"""Recover student and department note text for each request (joker evidence).

Rows in the original department registration workbooks are linked to prepared
requests by (term, course, form completion time). Student IDs are never read
into the output; only the request ID, the note text and where it came from.
A note that cannot be linked to exactly one request is reported, not guessed.
"""
from pathlib import Path as _Path
import sys as _sys
_ROOT=_Path(__file__).resolve().parent.parent
_sys.path[:0]=[str(_ROOT/'pipeline'),str(_ROOT/'last-and-final-system')]
import re
import sys
import zipfile
from pathlib import Path

import pandas as pd

from capsis_data import normalize as nz  # noqa: E402
from capsis_data.build import FORM_FIELDS, STUDENT_NOTE  # noqa: E402
from capsis_data.readers import col, read_sheet, sheet_names  # noqa: E402

ZIP = _ROOT / 'last_final_data/real department data.zip'

# Explicit "any section" wording. "restriction removed for all levels" does not
# match because "all" must be followed by a section word.
JOKER = re.compile(
    r"(?<!n't take )(?<!cant take )(?<!cannot take )(?<!not take )(?<!n't )(?<!not )"
    r"\b(?:any|all)\s+(?:of\s+the\s+|available\s+)?(?:sec(?:tion)?s?|lab\s+sec(?:tion)?s?)\b"
    r"(?!\s+(?:are|were|of|have|in)\b)(?!\s+is\s+(?:full|closed))"
    r"|\bwhichever\s+sec|\bwhatever\s+sec|\bany\s+available\b|\bno\s+(?:section\s+)?preference\b"
    r"|\bdoes(?:n'?t| not)\s+matter\s+which\b",
    re.I)


def staff_texts(row):
    out = []
    for c, v in row.items():
        name = str(c)
        if name.startswith('_') or name.lower() in FORM_FIELDS or name == STUDENT_NOTE:
            continue
        text = nz.clean_text(v)
        if text and (re.search(r'[A-Za-z]{2}', text) or nz.crn(text)):
            out.append((name, text))
    return out


def scan(extract_dir):
    rows = []
    for path in sorted(Path(extract_dir).glob('*/*registration*.xlsx')):
        term = path.parent.name
        for sheet in sheet_names(str(path)):
            df = read_sheet(str(path), sheet)
            c_id, c_course, c_crn = col(df, 'ID number'), col(df, 'Course no.'), col(df, 'CRN')
            c_end = col(df, 'Completion time')
            if c_id is None or c_end is None:
                continue
            tab_course, _ = nz.course(sheet if re.search(r'\d{3}', sheet) else '')
            for _, r in df.iterrows():
                if not nz.student_id(r[c_id]):
                    continue
                code = (nz.course(r[c_course])[0] if c_course else None) or tab_course
                end = pd.to_datetime(r[c_end], errors='coerce')
                if not code:
                    continue
                note = nz.clean_text(r[STUDENT_NOTE]) if STUDENT_NOTE in df.columns else None
                rows.append(dict(term_code=term, course=code, completion_time=end.floor('s') if pd.notna(end) else pd.NaT,
                    workbook=path.name, sheet=sheet,
                    crn_cell=nz.clean_text(r[c_crn]) if c_crn else None,
                    student_note=note, department_notes=staff_texts(r)))
    return pd.DataFrame(rows)


def link(requests, extract_dir):
    """Return one row per request with its note text, plus unlinked raw rows."""
    raw = scan(extract_dir)
    req = requests.copy()
    req['completion_time'] = pd.to_datetime(req.completion_time, errors='coerce').dt.floor('s')
    key = ['term_code', 'course', 'completion_time']
    counts = req.groupby(key).size()
    ambiguous = set(counts[counts > 1].index)
    index = {k: rid for k, rid in zip(map(tuple, req[key].values), req.request_id)}
    # Staff-added rows have no completion time: link them only when exactly one
    # untimed request in that course names the same CRN.
    untimed = req[req.completion_time.isna()]
    by_crn = {}
    for t, c, crn, rid in zip(untimed.term_code.astype(str), untimed.course, untimed.requested_crn.fillna(''), untimed.request_id):
        by_crn.setdefault((t, c, str(crn)), []).append(rid)
    linked, unlinked = {}, []
    for r in raw.itertuples():
        if pd.isna(r.completion_time):
            first = nz.crn(r.crn_cell) if r.crn_cell else None
            hits = by_crn.get((str(r.term_code), r.course, first or ''), []) if first else []
            if len(hits) != 1:
                unlinked.append(dict(term_code=r.term_code, course=r.course, workbook=r.workbook, sheet=r.sheet,
                    reason='no completion time and no unique untimed request with this CRN'))
                continue
            k = None; rid = hits[0]
        else:
            k = (str(r.term_code), r.course, r.completion_time); rid = index.get(k)
        if k is not None and (k in ambiguous or k not in index):
            unlinked.append(dict(term_code=r.term_code, course=r.course, workbook=r.workbook, sheet=r.sheet,
                reason='several requests share this course and time' if k in ambiguous else 'no prepared request with this course and time'))
            continue
        item = linked.setdefault(rid, dict(student_notes=set(), department_notes=set(), crn_cells=set(), sheets=set()))
        if r.student_note:
            item['student_notes'].add(r.student_note)
        for column, text in r.department_notes:
            item['department_notes'].add(f'[{column}] {text}')
        if r.crn_cell:
            item['crn_cells'].add(r.crn_cell)
        item['sheets'].add(f'{r.workbook} / {r.sheet}')
    out = []
    for rid in req.request_id:
        item = linked.get(rid)
        student = ' | '.join(sorted(item['student_notes'])) if item else ''
        department = ' | '.join(sorted(item['department_notes'])) if item else ''
        cells = ' | '.join(sorted(item['crn_cells'])) if item else ''
        out.append(dict(request_id=rid, linked_to_workbook=item is not None,
            student_note_text=student, department_note_text=department, crn_cell_text=cells,
            joker_in_student_note=bool(JOKER.search(student)),
            joker_in_department_note=bool(JOKER.search(department)),
            joker_in_crn_cell=bool(JOKER.search(cells))))
    return pd.DataFrame(out).set_index('request_id'), pd.DataFrame(unlinked)


def extract(target):
    target = Path(target)
    if not target.exists():
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(target)
    return target

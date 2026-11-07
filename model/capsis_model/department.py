"""Everything else the department gave us that was known when a request arrived, as inputs for
every model (plain GB, GB + graph features and the GNN get the same columns).

Sources: the Resis section inventory (final enrollment, public limits, shared rooms, last term's
course totals), the registrar's override log (timestamped grants), the clean requests table
and students' final schedules (only to take the student's own seat out).

Seats at form opening use the department's rule (2 November 2026: final minus granted = request
time) on the section totals: final enrolled minus the students staff placed there. The student's
own seat is removed using their final schedule, so the count is the same whatever staff decided
for them; students without a schedule file are unknown (NaN). The override log only counts grants
dated before the request was submitted, never the student's own grant for the requested course.

Not added: the request form's type (courses or labs) is the same as is_lab, and credits are
only recorded for 202710, so they are empty in both development terms.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .data import TERMS_ORDER

SEAT_FEATURES = ["free_seats_at_open", "room_seats_left_at_open"]
OVERRIDE_FEATURES = ["cap_overrides_before", "student_overrides_before"]
FORM_FEATURES = ["note_required_course", "n_submissions", "instructor"]
HISTORY_FEATURES = ["course_extra_seats_prev_term", "course_capacity_requests_prev_term"]
DEPARTMENT_FEATURES = SEAT_FEATURES + OVERRIDE_FEATURES + FORM_FEATURES + HISTORY_FEATURES

PLACED = ("placed_requested", "placed_alternative")
SEMESTERS = {"Spring 2024-2025": 202520, "Fall 2025-2026": 202610, "Spring 2025-2026": 202620,
             "Fall 2026-2027": 202710}


def _course(s: pd.Series) -> pd.Series:
    return s.astype(str).str.upper().str.replace(r"\s+", " ", regex=True).str.strip()


def _crn(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype("Int64")


def load_department(clean_dir: str | Path, resis_dir: str | Path) -> dict[str, pd.DataFrame]:
    c, r = Path(clean_dir), Path(resis_dir)
    return {
        "enrollments": pd.read_csv(c / "enrollments.csv", low_memory=False),
        "overrides": pd.read_csv(c / "overrides.csv", low_memory=False),
        "resis_sections": pd.read_csv(r / "sections.csv", low_memory=False),
        "resis_meetings": pd.read_csv(r / "meetings.csv", low_memory=False),
        "resis_courses": pd.read_csv(r / "course_sections_by_semester.csv", low_memory=False),
    }


def _seats(f, dept, decisions) -> pd.DataFrame:
    """free_seats_at_open and room_seats_left_at_open for each option row."""
    enr = dept["enrollments"]
    final = set(zip(enr["term_code"].astype(int), enr["student"].astype(str), _crn(enr["crn"]),
                    strict=True))
    has_schedule = set(zip(enr["term_code"].astype(int), enr["student"].astype(str), strict=True))
    p = decisions[decisions["outcome"].isin(PLACED)].assign(
        crn=lambda d: _crn(d["placed_crn"]), student=lambda d: d["student"].astype(str),
        term_code=lambda d: d["term_code"].astype(int))
    p = p.dropna(subset=["crn"])
    placed = p.groupby(["term_code", "crn"]).size()
    placed_by = p.groupby(["term_code", "crn", "student"]).size()

    rs = dept["resis_sections"].assign(crn=lambda d: _crn(d["crn"])).drop_duplicates(
        ["term_code", "crn"]).set_index(["term_code", "crn"])
    rm = dept["resis_meetings"].assign(crn=lambda d: _crn(d["crn"]))
    rm = rm[rm["room_capacity"].notna() & rm["group_enrolled"].notna()]
    rooms = {k: g for k, g in rm.groupby(["term_code", "crn"])}

    def taken(term, student, crns):
        """Seats in crns held at form opening by everyone except this student."""
        mine = sum((term, student, c) in final for c in crns)
        others = sum(placed.get((term, c), 0) - placed_by.get((term, c, student), 0) for c in crns)
        return mine + others

    free, room = [], []
    for term, student, oid in zip(f["term_code"].astype(int), f["student"].astype(str),
                                  f["option_id"].astype(str), strict=True):
        if not oid.isdigit() or (term, student) not in has_schedule:
            free.append(np.nan)
            room.append(np.nan)
            continue
        crn = int(oid)
        if (term, crn) in rs.index:
            s = rs.loc[(term, crn)]
            free.append(float(s["public_limit"] - (s["enrolled"] - taken(term, student, [crn]))))
        else:
            free.append(np.nan)
        left = []
        for m in rooms.get((term, crn), pd.DataFrame()).itertuples():
            group = [int(g) for g in str(m.group_crns).split()] if pd.notna(m.group_crns) else [crn]
            left.append(m.room_capacity - (m.group_enrolled - taken(term, student, group)))
        room.append(float(min(left)) if left else np.nan)
    return pd.DataFrame({"free_seats_at_open": free, "room_seats_left_at_open": room},
                        index=f.index)


def _overrides(f, dept, requests) -> pd.DataFrame:
    """Grants dated before the request was submitted: capacity overrides in this section for other
    students, and the student's own overrides this term in other courses."""
    ov = dept["overrides"].assign(
        crn=lambda d: _crn(d["crn"]), course=lambda d: _course(d["course"]),
        student=lambda d: d["student"].astype(str),
        date=lambda d: pd.to_datetime(d["activity_date"], errors="coerce"))
    ov = ov.dropna(subset=["date"])
    req = requests.set_index("request_id")
    submitted = pd.to_datetime(req["completion_time"], errors="coerce").fillna(
        pd.to_datetime(req["start_time"], errors="coerce"))
    same = pd.concat([_course(req["course"]), _course(req["cross_listed_as"])], axis=1)
    cap = ov[ov["override_code"].eq("EA_CAP")]
    cap = {k: g for k, g in cap.groupby(["term_code", "crn"])}
    own = {k: g for k, g in ov.groupby(["term_code", "student"])}

    n_cap, n_own = [], []
    for term, student, oid, rid in zip(f["term_code"].astype(int), f["student"].astype(str),
                                       f["option_id"].astype(str), f["request_id"], strict=True):
        at = submitted.get(rid, pd.NaT)
        if pd.isna(at):
            n_cap.append(np.nan)
            n_own.append(np.nan)
            continue
        if oid.isdigit():
            g = cap.get((term, int(oid)))
            n_cap.append(0.0 if g is None else float(((g["date"] < at) & g["student"].ne(student)).sum()))
        else:
            n_cap.append(np.nan)
        h = own.get((term, student))
        mine = set(same.loc[rid]) if rid in same.index else set()
        n_own.append(0.0 if h is None else float(((h["date"] < at) & ~h["course"].isin(mine)).sum()))
    return pd.DataFrame({"cap_overrides_before": n_cap, "student_overrides_before": n_own},
                        index=f.index)


def _history(f, dept) -> pd.DataFrame:
    """Extra seats staff gave in the course, and capacity requests for it, in the previous term."""
    t = dept["resis_courses"].assign(course=lambda d: _course(d["course"])).set_index("course")
    prev = {b: a for a, b in zip(TERMS_ORDER, TERMS_ORDER[1:], strict=False)}
    label = {v: k for k, v in SEMESTERS.items()}
    out = pd.DataFrame(np.nan, index=f.index, columns=HISTORY_FEATURES)
    course = _course(f["course"])
    for term, rows in f.groupby(f["term_code"].astype(int)).groups.items():
        before = label.get(prev.get(term))
        if before is None:
            continue
        for col, name in (("extra seats given", HISTORY_FEATURES[0]),
                          ("requests", HISTORY_FEATURES[1])):
            col = f"{before} | {col}"
            if col in t:
                out.loc[rows, name] = course.loc[rows].map(t[col]).astype(float).to_numpy()
    return out


def department_features(frame: pd.DataFrame, dept: dict[str, pd.DataFrame],
                        requests: pd.DataFrame, decisions: pd.DataFrame) -> pd.DataFrame:
    """Add DEPARTMENT_FEATURES to the model frame."""
    f = frame.copy()
    f = f.join(_seats(f, dept, decisions)).join(_overrides(f, dept, requests)).join(_history(f, dept))
    req = requests.set_index("request_id")
    f["note_required_course"] = f["request_id"].map(
        req["note_required_course"].astype(str).str.lower().map({"true": 1.0, "false": 0.0}))
    f["n_submissions"] = pd.to_numeric(f["request_id"].map(req["n_submissions"]), errors="coerce")
    f["instructor"] = f["instructor"].astype(str).replace({"nan": "NA", "": "NA", "<NA>": "NA"})
    return f

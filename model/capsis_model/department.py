"""Everything else the department gave us that was known when a request arrived, as inputs for
every learned model (plain GB and GB + graph features get the same columns).

Sources: the Resis section inventory (final enrollment, public limits, shared rooms, last term's
course totals), the registrar's override log (timestamped grants), the clean requests table
and students' final schedules (only to take the student's own seat out).

Seats at form opening use the department's rule (2 November 2026: final minus granted = request
time) on the section totals: final enrolled minus everyone granted a seat there after the form
opened (form placements and capacity overrides). The student's own seat is removed using their
final schedule, so the count is the same whatever staff decided for them; a student missing from
the final schedules holds no seat. The override log only counts grants
dated before the request was submitted, never the student's own grant for the requested course.

Not added: the request form's type (courses or labs) is the same as is_lab, and credits are
only recorded for 202710, so they are empty in both development terms.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .data import TERMS_ORDER

SEAT_FEATURES = ["free_seats_at_open", "room_seats_left_at_open", "fill_at_open",
                 "course_room_left"]


def joint_room_left(sections: dict[int, list[tuple]], left: dict[tuple, float]) -> float:
    """Maximum whole students fitting every meeting of all listed sections.

    A shared room/time is one resource, and each student consumes one seat in every
    meeting of their section. Every listed section must have complete, verified
    meeting constraints; otherwise the course total is unknown (NaN), not a total
    of only the meetings or sections we happen to know.
    """
    from scipy.optimize import Bounds, LinearConstraint, milp

    if not sections or any(not keys for keys in sections.values()):
        return float("nan")
    crns = list(sections)
    groups = sorted({k for keys in sections.values() for k in keys})
    if any(g not in left or not np.isfinite(left[g]) for g in groups):
        return float("nan")
    a = np.array([[1.0 if g in sections[c] else 0.0 for c in crns] for g in groups])
    b = np.floor([max(float(left[g]), 0.0) for g in groups])
    res = milp(-np.ones(len(crns)), integrality=np.ones(len(crns)),
               bounds=Bounds(0, np.inf), constraints=LinearConstraint(a, -np.inf, b),
               options={"mip_rel_gap": 0.0})
    if not res.success:
        return float("nan")
    # The integer solver may return values a numerical tolerance away from an integer.
    # Check its integer allocation against every resource; never round an LP bound.
    allocation = np.rint(res.x)
    if np.any(allocation < 0) or np.any(a @ allocation > b):
        return float("nan")
    return float(allocation.sum())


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


def _fixed_rooms(meetings: pd.DataFrame) -> pd.DataFrame:
    from .cleaning import fix_room_sizes

    return fix_room_sizes(meetings)


def load_department(clean_dir: str | Path, resis_dir: str | Path) -> dict[str, pd.DataFrame]:
    c, r = Path(clean_dir), Path(resis_dir)
    return {
        "enrollments": pd.read_csv(c / "enrollments.csv", low_memory=False),
        "overrides": pd.read_csv(c / "overrides.csv", low_memory=False),
        "resis_sections": pd.read_csv(r / "sections.csv", low_memory=False),
        "resis_meetings": _fixed_rooms(pd.read_csv(r / "meetings.csv", low_memory=False)),
        "resis_courses": pd.read_csv(r / "course_sections_by_semester.csv", low_memory=False),
    }


def _submitted(requests: pd.DataFrame) -> pd.Series:
    """When each request was submitted (completion time, else start time), by request_id."""
    req = requests.set_index("request_id")
    return pd.to_datetime(req["completion_time"], errors="coerce").fillna(
        pd.to_datetime(req["start_time"], errors="coerce"))


def form_opened(f: pd.DataFrame, requests: pd.DataFrame) -> pd.Series:
    """{term_code: when the request form opened} = the term's first submission, over every request
    of the term (labelled or not), grouped by the requests' own term: whether a request has a label
    or option rows must not move the cutoff (review of PR #49, decision 69). The model frame only
    supplies the term when the requests table has none."""
    submitted = _submitted(requests)
    if "term_code" in requests:
        term = requests.set_index("request_id")["term_code"].astype(int)
    else:
        term = f.drop_duplicates("request_id").set_index("request_id")["term_code"].astype(int)
    return submitted.groupby(submitted.index.map(term)).min()


def _seats(f, dept, decisions, requests) -> pd.DataFrame:
    """free_seats_at_open, room_seats_left_at_open and fill_at_open for each option row.

    Seats taken at form opening = final enrolled minus everyone who got into the section after the
    form opened (placed through the form, a section staff opened included, or given a capacity
    override (EA_CAP) dated after the form opened and used) and minus the student's own final seat, so the count does not depend on what
    staff decided for this student. Registration blocks a full section without an override, and no
    section with a negative count had a capacity override before the form opened: removing only
    the form's placements left 149 requests "over capacity at form open" (Karen, 15 Nov 2026). A
    student missing from the final schedules holds no seat there (own seat 0). Free seats use the
    published capacity (the option's capacity: the RESIS limit, decision 46)."""
    enr = dept["enrollments"]
    final = set(zip(enr["term_code"].astype(int), enr["student"].astype(str), _crn(enr["crn"]),
                    strict=True))
    # every placement staff made, a section they opened included (it did not exist at form open)
    p = decisions[decisions["outcome"].isin([*PLACED, "placed_new_section"])].assign(
        crn=lambda d: _crn(d["placed_crn"]), student=lambda d: d["student"].astype(str),
        term_code=lambda d: d["term_code"].astype(int))
    p = p.dropna(subset=["crn"])
    ov = dept["overrides"]
    if "used" in ov:  # an override the student never used took no seat
        ov = ov[ov["used"].astype(str).str.lower().eq("true")]
    ov = ov[ov["override_code"].eq("EA_CAP")].assign(
        crn=lambda d: _crn(d["crn"]), student=lambda d: d["student"].astype(str),
        term_code=lambda d: d["term_code"].astype(int),
        date=lambda d: pd.to_datetime(d["activity_date"], errors="coerce"))
    opened = form_opened(f, requests)
    ov = ov[ov["date"] >= ov["term_code"].map(opened)].dropna(subset=["crn"])
    # (term, crn) -> students who got in after the form opened AND are still in the section at
    # the end: only they are part of the final count. A grant used and later dropped is not in the
    # final count, so subtracting it would create a seat that never existed (review of PR #49,
    # decision 72). A grantee with no final schedule at all cannot be checked: not subtracted,
    # counted in seats_at_open_unverified instead.
    has_schedule = set(zip(enr["term_code"].astype(int), enr["student"].astype(str), strict=True))
    added, unverified = {}, {}
    for t, c, s in [*zip(p["term_code"], p["crn"], p["student"], strict=True),
                    *zip(ov["term_code"], ov["crn"], ov["student"], strict=True)]:
        if (t, s, int(c)) in final:
            added.setdefault((t, int(c)), set()).add(s)
        elif (t, s) not in has_schedule:
            unverified.setdefault((t, int(c)), set()).add(s)

    rs = dept["resis_sections"].assign(crn=lambda d: _crn(d["crn"])).drop_duplicates(
        ["term_code", "crn"]).set_index(["term_code", "crn"])
    rm = dept["resis_meetings"].assign(
        crn=lambda d: _crn(d["crn"]),
        room_capacity=lambda d: pd.to_numeric(d["room_capacity"], errors="coerce"),
        group_enrolled=lambda d: pd.to_numeric(d["group_enrolled"], errors="coerce"))
    # Assess completeness before dropping anything: an unknown mandatory lab must
    # not leave just its lecture as an apparently verified section constraint.
    known = np.isfinite(rm[["room_capacity", "group_enrolled"]]).all(axis=1)
    complete = known.groupby([rm["term_code"], rm["crn"]]).all()
    rooms = {k: g for k, g in rm.groupby(["term_code", "crn"]) if complete.loc[k]}

    def later(term, student, crns):
        """Seats in crns that were not taken at form opening: the student's own final seat and
        everyone else who got in after the form opened."""
        mine = sum((term, student, c) in final for c in crns)
        return mine + sum(len(added.get((term, c), set()) - {student}) for c in crns)

    cap = pd.to_numeric(f.get("capacity", pd.Series(np.nan, index=f.index)), errors="coerce")
    free, room, fill, unknown = [], [], [], []
    for term, student, oid, capacity in zip(f["term_code"].astype(int), f["student"].astype(str),
                                            f["option_id"].astype(str), cap, strict=True):
        if not oid.isdigit():
            free.append(np.nan)
            room.append(np.nan)
            fill.append(np.nan)
            unknown.append(np.nan)
            continue
        crn = int(oid)
        unknown.append(float(len(unverified.get((term, crn), set()) - {student})))
        if pd.isna(capacity) and (term, crn) in rs.index:  # no option capacity: the RESIS limit
            capacity = float(rs.loc[(term, crn), "public_limit"])
        if (term, crn) in rs.index and pd.notna(capacity):
            # more students got in later than are enrolled at the end (some dropped): none at open
            at_open = max(float(rs.loc[(term, crn), "enrolled"]) - later(term, student, [crn]), 0.0)
            free.append(capacity - at_open)
            fill.append(at_open / max(capacity, 1.0))
        else:
            free.append(np.nan)
            fill.append(np.nan)
        left = []
        for m in rooms.get((term, crn), pd.DataFrame()).itertuples():
            group = [int(g) for g in str(m.group_crns).split()] if pd.notna(m.group_crns) else [crn]
            left.append(m.room_capacity - max(m.group_enrolled - later(term, student, group), 0))
        room.append(float(min(left)) if left else np.nan)

    # Course-level room left (decision 73): every meeting of the course's listed sections, one
    # group per room AND time (sections taught together share it; the same room at another time is
    # another group), seats taken at form opening as above for the whole group (no one student's
    # own seat), and the joint limit over all groups.
    def group_key(m):
        return (str(getattr(m, "room", "")), str(getattr(m, "days", "")),
                str(getattr(m, "start_24", "")), str(getattr(m, "end_24", "")))

    meet, gleft = {}, {}
    for (t, c), g in rooms.items():
        keys = []
        for m in g.itertuples():
            grp = ([int(x) for x in str(m.group_crns).split()] if pd.notna(m.group_crns) else [c])
            taken = max(m.group_enrolled - sum(len(added.get((t, x), ())) for x in grp), 0)
            key = (t,) + group_key(m)
            gleft[key] = min(gleft.get(key, np.inf), m.room_capacity - taken)
            keys.append(key)
        meet[(t, c)] = keys
    listed = f[f["option_id"].astype(str).str.isdigit()]
    cache, course_left = {}, {}
    for (t, rid), g in listed.groupby([listed["term_code"].astype(int), listed["request_id"]]):
        crns = tuple(sorted({int(o) for o in g["option_id"].astype(str)}))
        if (t, crns) not in cache:
            cache[(t, crns)] = joint_room_left({c: meet.get((t, c), []) for c in crns}, gleft)
        course_left[rid] = cache[(t, crns)]
    return pd.DataFrame({"free_seats_at_open": free, "room_seats_left_at_open": room,
                         "fill_at_open": fill, "seats_at_open_unverified": unknown,
                         "course_room_left": f["request_id"].map(course_left).to_numpy()},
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
    submitted = _submitted(requests)
    same = pd.concat([_course(req["course"]), _course(req["cross_listed_as"])], axis=1)
    cap = ov[ov["override_code"].eq("EA_CAP")]
    cap = {k: g for k, g in cap.groupby(["term_code", "crn"])}
    own = {k: g for k, g in ov.groupby(["term_code", "student"])}
    # The student's own overrides count only before the form opened (the term's first
    # submission): overrides entered while the form is open are staff deciding this same round
    # of requests, which the model would not have at form close (DATA_CLEANING.md #27).
    opened = form_opened(f, requests)

    n_cap, n_own = [], []
    for term, student, oid, rid in zip(f["term_code"].astype(int), f["student"].astype(str),
                                       f["option_id"].astype(str), f["request_id"], strict=True):
        h = own.get((term, student))
        mine = set(same.loc[rid]) if rid in same.index else set()
        start = opened.get(term, pd.NaT)
        n_own.append(np.nan if pd.isna(start) else 0.0 if h is None else
                     float(((h["date"] < start) & ~h["course"].isin(mine)).sum()))
        at = submitted.get(rid, pd.NaT)
        if pd.isna(at) or not oid.isdigit():
            n_cap.append(np.nan)
            continue
        g = cap.get((term, int(oid)))
        n_cap.append(0.0 if g is None else float(((g["date"] < at) & g["student"].ne(student)).sum()))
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
    f = f.join(_seats(f, dept, decisions, requests)).join(_overrides(f, dept, requests)).join(_history(f, dept))
    req = requests.set_index("request_id")
    f["note_required_course"] = f["request_id"].map(
        req["note_required_course"].astype(str).str.lower().map({"true": 1.0, "false": 0.0}))
    f["n_submissions"] = pd.to_numeric(f["request_id"].map(req["n_submissions"]), errors="coerce")
    f["instructor"] = f["instructor"].astype(str).replace({"nan": "NA", "": "NA", "<NA>": "NA"})
    return f

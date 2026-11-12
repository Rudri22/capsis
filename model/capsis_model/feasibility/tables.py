"""Build engine inputs from the capsis_data clean tables, without leaking post-decision data.

    checker = Checker.from_clean("../clean")             # or Checker(tables_dict)
    results = checker.check(request_id, "21215")         # an option id: a CRN or "NEW"

Leakage guards (SCRUM-8, SCRUM-50):
  * `enrollment_post_decision` is never read. Seats at request time are unknown in the exports,
    so R6/R8 report WARN unless `request_time_seats` is passed (crn, capacity, enrollment).
  * Final student schedules are post-decision. They are used for clash checks only after every
    section of the requested course is removed, and R2 is reported as unchecked.
  * An override counts only if it was granted before the request was submitted.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pandas as pd

from .config import Config
from .engine import check
from .types import (
    ALT,
    NEW,
    REQ,
    Meeting,
    Option,
    Request,
    RuleResult,
    Section,
    Student,
    TermData,
    course_codes,
)


def _int(v):
    try:
        return None if pd.isna(v) else int(float(v))
    except (TypeError, ValueError):
        return None


def _float(v):
    try:
        return None if pd.isna(v) else float(str(v).strip())
    except (TypeError, ValueError):
        return None


def _str(v):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    s = str(v).strip()
    if s.endswith(".0") and s[:-2].isdigit():  # CRNs read back from CSV as floats
        s = s[:-2]
    return s or None


def _meetings(rows: pd.DataFrame) -> tuple[Meeting, ...]:
    out = []
    for r in rows.itertuples(index=False):
        out.append(
            Meeting(
                days=_str(getattr(r, "days", None)) or "",
                start=_int(getattr(r, "start_minute", None)),
                end=_int(getattr(r, "end_minute", None)),
                component=_str(getattr(r, "component", None)) or "lecture",
                room=_str(getattr(r, "room", None)),
            )
        )
    return tuple(out)


class Checker:
    """One term-aware checker over the clean tables. Caches sections and students per term."""

    def __init__(
        self,
        tables: dict[str, pd.DataFrame],
        config: Config | None = None,
        *,
        request_time_seats: pd.DataFrame | None = None,
        term_data: dict[int, TermData] | None = None,
    ):
        self.t = {k: (v.copy() if v is not None else None) for k, v in tables.items()}
        self.config = config
        self.seats = request_time_seats
        self._extra = term_data or {}  # department tables (prereqs, limits...) per term
        self._terms: dict[int, TermData] = {}
        req = self.t["requests"]
        self._requests = {_str(r["request_id"]): r for _, r in req.iterrows()}

    @classmethod
    def from_clean(cls, clean_dir: str | Path, **kwargs) -> Checker:
        d = Path(clean_dir)
        names = ["requests", "sections", "meetings", "enrollments", "enrollment_meetings",
                 "overrides"]
        tables = {}
        for n in names:
            p = d / f"{n}.csv"
            tables[n] = pd.read_csv(p, low_memory=False) if p.exists() else None
        return cls(tables, **kwargs)

    # --- term ----------------------------------------------------------------------------

    def term(self, term_code: int) -> TermData:
        if term_code in self._terms:
            return self._terms[term_code]
        sec = self.t["sections"]
        sec = sec[sec["term_code"].astype(int) == int(term_code)]
        meet = self.t.get("meetings")
        by_crn = (
            {k: g for k, g in meet[meet["term_code"].astype(int) == int(term_code)].groupby(
                meet["crn"].map(_str))}
            if meet is not None else {}
        )
        seats = {}
        if self.seats is not None:
            s = self.seats
            if "term_code" in s:
                s = s[s["term_code"].astype(int) == int(term_code)]
            seats = {_str(r["crn"]): (_int(r.get("capacity")), _int(r.get("enrollment")))
                     for _, r in s.iterrows()}
        sections = {}
        for _, r in sec.iterrows():
            crn = _str(r["crn"])
            rows = by_crn.get(crn)
            meetings = _meetings(rows) if rows is not None and len(rows) else _meetings(
                pd.DataFrame([r]))
            cap, enrol = seats.get(crn, (None, None))
            sections[crn] = Section(
                crn=crn,
                course=_str(r["course"]) or "",
                meetings=meetings,
                cross_listed_as=_str(r.get("cross_listed_as")),
                number=_str(r.get("section")),
                capacity_at_request=cap,
                enrollment_at_request=enrol,  # never enrollment_post_decision
                room=_str(r.get("room")),
                room_capacity=_int(r.get("room_capacity")),
                instructor=_str(r.get("instructor")),
                credits=_float(r.get("credits")),
            )
        extra = self._extra.get(int(term_code), TermData())
        data = TermData(
            sections=sections,
            room_capacity=dict(extra.room_capacity),
            prereqs=extra.prereqs,
            section_restrictions=extra.section_restrictions,
            approved_limits=extra.approved_limits,
            instructor_availability=extra.instructor_availability,
            credit_limits=extra.credit_limits,
            course_credits=extra.course_credits,
        )
        self._terms[term_code] = data
        return data

    # --- request -------------------------------------------------------------------------

    def _student(self, row, term: TermData) -> Student:
        term_code = int(row["term_code"])
        sid = _str(row["student"])
        enr = self.t.get("enrollments")
        regs, source = (), "unknown"
        if enr is not None:
            mine = enr[(enr["term_code"].astype(int) == term_code) & (enr["student"] == sid)]
            if len(mine):
                source = "final_schedule"
                em = self.t.get("enrollment_meetings")
                found = []
                for _, e in mine.iterrows():
                    crn = _str(e["crn"])
                    if crn in term.sections:
                        found.append(term.sections[crn])
                    elif em is not None:  # section missing from the schedule export
                        rows = em[(em["term_code"].astype(int) == term_code)
                                  & (em["student"] == sid) & (em["crn"].map(_str) == crn)]
                        found.append(Section(crn, _str(e["course"]) or "", _meetings(rows)))
                    else:
                        found.append(Section(crn, _str(e["course"]) or ""))
                regs = tuple(found)
        overrides = set()
        ov = self.t.get("overrides")
        submitted = pd.to_datetime(row.get("start_time"), errors="coerce")
        if ov is not None and pd.notna(submitted):
            mine = ov[(ov["term_code"].astype(int) == term_code) & (ov["student"] == sid)]
            for _, o in mine.iterrows():
                granted = pd.to_datetime(o.get("activity_date"), errors="coerce")
                if pd.isna(granted) or granted >= submitted:
                    continue  # granted after the request: that is the decision, not an input
                code = (_str(o.get("override_code")) or "").upper()
                for c in course_codes(_str(o.get("course"))):
                    overrides.add((code, c))
                if crn := _str(o.get("crn")):
                    overrides.add((code, crn))
        return Student(
            id=sid,
            major=_str(row.get("major")),
            class_code=_str(row.get("class_code")),
            level=("GR" if (_int(row.get("class_level")) or 0) >= 5 else "UG")
            if _int(row.get("class_level")) is not None else None,
            registrations=regs,
            registrations_source=source,
            overrides=frozenset(overrides),
        )

    def request(self, request_id) -> tuple[Request, TermData]:
        row = self._requests[_str(request_id)]
        term = self.term(int(row["term_code"]))
        course = _str(row["course"]) or ""
        if cross := _str(row.get("cross_listed_as")):
            course = f"{course} / {cross}"
        req = Request(
            id=_str(row["request_id"]),
            student=self._student(row, term),
            course=course,
            requested_crn=_str(row.get("requested_crn")),
            has_petition=bool(row.get("has_petition")) if pd.notna(row.get("has_petition")) else False,
            petition_approved=row.get("petition_approved", False) in (True, 1),
        )
        return req, term

    def option(self, req: Request, term: TermData, option_id) -> Option:
        oid = _str(option_id)
        if oid == NEW:
            return Option(NEW, Section(None, req.course.split(" / ")[0]))
        section = term.sections.get(oid) or Section(oid, "")
        return Option(REQ if oid == req.requested_crn else ALT, section)

    def check(self, request_id, option_id, *, stop_on_fail: bool = False) -> list[RuleResult]:
        """All rules for one (request, option id). Defaults to stop_on_fail=False so the
        evaluation sees every violation, not only the first."""
        req, term = self.request(request_id)
        return check(req, self.option(req, term, option_id), term, self.config,
                     stop_on_fail=stop_on_fail)

    def check_many(self, pairs) -> dict[tuple, list[RuleResult]]:
        out = defaultdict(list)
        for rid, oid in pairs:
            out[(rid, oid)] = self.check(rid, oid)
        return dict(out)

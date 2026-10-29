"""Decisions per request (with source and confidence) and the request x section options table.

Order of evidence for where a student was placed (SCRUM-7 rule, extended so that requests
with no written decision can still be resolved):

  1. staff_note  the decoded staff note (CRN > section number > requested CRN if staff
                 granted without naming a section)
  2. override    an override granted for that student and course
  3. schedule    the section the student is enrolled in at the end (final student schedule);
                 a student present in the schedule file but not in the course = not placed

Confidence: high = staff wrote it; medium = override or enrolled per schedule;
low = "not placed" inferred only from absence in the schedule. `train_default` marks the
rows the team's default training set uses (high + medium); low rows are kept so the team can
decide, and excluded statuses (duplicate, already registered, withdrawn) are never labels.
"""

import bisect

import pandas as pd

from . import normalize as nz
from .decisions import decode

EXCLUDED = {"duplicate", "already_registered", "withdrawn"}


def build_decisions(
    req: pd.DataFrame,
    sections: pd.DataFrame,
    enrollments: pd.DataFrame,
    overrides: pd.DataFrame,
    schedule_students: set,
    crn_aliases: dict | None = None,
) -> pd.DataFrame:
    alias = crn_aliases or {}
    sec_lookup = {(r.course, str(r.section)): r.crn for r in sections.itertuples()}
    course_of = dict(zip(sections["crn"], sections["course"], strict=True))
    cap_of = dict(zip(sections["crn"], sections["capacity"], strict=True))
    enrolled = (
        enrollments.groupby(["student", "course"])["crn"].apply(list).to_dict()
        if len(enrollments)
        else {}
    )
    ovr = overrides.groupby(["student", "course"]) if len(overrides) else None
    ovr_keys = set(ovr.groups) if ovr is not None else set()

    out = []
    for r in req.itertuples():
        num = nz.course_number(r.course)
        d = decode(list(r.staff_texts), num)
        d.crn = alias.get(d.crn, d.crn)
        courses = {r.course} | ({r.cross_listed_as} if r.cross_listed_as else set())
        enr = [c for k in courses for c in enrolled.get((r.student, k), [])]
        has_override = any((r.student, k) in ovr_keys for k in courses)
        rec = {
            "request_id": r.request_id,
            "staff_status": d.status,
            "note_crn": d.crn,
            "note_section": d.section,
            "note_new_section": d.new_section,
            "note_other_course": d.other_course,
            "note_conflict": d.conflict,
            "note_columns": ";".join(d.evidence),
            "enrolled_crns": ";".join(enr),
            "has_override": has_override,
            "in_schedule_file": r.student in schedule_students,
        }

        placed, new, source, conf, section_from = None, False, None, None, None
        status = d.status
        if status == "placed":
            source, conf = "staff_note", "high"
            if d.crn:
                placed, section_from = d.crn, "note_crn"
            elif d.section and (r.course, d.section) in sec_lookup:
                placed, section_from = sec_lookup[(r.course, d.section)], "note_section"
            elif d.new_section:
                new, section_from = True, "note_new_section"
            elif enr and not d.other_course and r.requested_crn not in enr:
                placed, section_from, conf = enr[0], "schedule", "medium"
            elif r.requested_crn:
                placed, section_from = r.requested_crn, "assumed_requested"
            elif enr:
                placed, section_from, conf = enr[0], "schedule", "medium"
            if d.new_section:
                # Staff say the seat is in a newly opened section. It is labelled on the NEW option
                # even if a later schedule export lists that section (SCRUM-7 rule 3).
                new = True
            if placed and course_of.get(placed) not in (None, *courses):
                rec["note_other_course"] = True  # CRN of another course (shuffled schedule)
            outcome = "placed"
        elif status == "rejected":
            outcome, source, conf = "rejected", "staff_note", "high"
        elif status in EXCLUDED:
            outcome, source, conf = status, "staff_note", "high"
        else:  # no_decision / pending / seats_available: fill from other sources
            if enr:
                outcome, placed, source, conf, section_from = (
                    "placed",
                    enr[0],
                    "schedule",
                    "medium",
                    "schedule",
                )
            elif has_override:
                g = pd.concat(
                    [ovr.get_group((r.student, k)) for k in courses if (r.student, k) in ovr_keys]
                )
                crns = [alias.get(c, c) for c in g["crn"] if c]
                placed = crns[0] if crns else r.requested_crn
                outcome, source, conf, section_from = (
                    "placed",
                    "override",
                    "medium",
                    ("override_crn" if crns else "assumed_requested"),
                )
            elif r.student in schedule_students:
                outcome, source, conf = "not_placed", "schedule", "low"
            else:
                outcome, source, conf = "unresolved", None, None

        if outcome == "placed":
            if new or (placed and cap_of.get(placed) == 0):
                kind = "placed_new_section"
            elif placed and placed == r.requested_crn:
                kind = "placed_requested"
            elif placed:
                kind = "placed_alternative"
            else:
                kind = "placed_section_unknown"
        else:
            kind = outcome
        rec.update(
            {
                "outcome": kind,
                "placed_crn": placed,
                "placed_in_new_section": kind == "placed_new_section",
                "section_from": section_from,
                "label_source": source,
                "label_confidence": conf,
                "schedule_disagrees": bool(
                    source == "staff_note" and placed and enr and placed not in enr
                ),
                "train_default": kind
                in {"placed_requested", "placed_alternative", "placed_new_section", "rejected"}
                and conf in ("high", "medium"),
            }
        )
        out.append(rec)
    return pd.DataFrame(out)


def build_options(
    req: pd.DataFrame,
    dec: pd.DataFrame,
    sections: pd.DataFrame,
    meetings: pd.DataFrame,
    enr_meetings: pd.DataFrame,
) -> pd.DataFrame:
    """One row per request x candidate section of the requested course, plus one NEW option.

    Features use only what was known when the request arrived (leakage rules): section
    capacity as published, room capacity, timing, demand from EARLIER requests, and clashes
    with the student's other courses (final schedule minus the requested course).
    """
    dec_by = dec.set_index("request_id")
    by_course = {c: g for c, g in sections.groupby("course")}
    meet_by_crn = {
        c: list(zip(g.days, g.start_minute, g.end_minute, strict=True))
        for c, g in meetings.groupby("crn")
    }
    stud_meets = {s: g for s, g in enr_meetings.groupby("student")} if len(enr_meetings) else {}
    earlier = EarlierRequests(req)

    rows = []
    for r in req.itertuples():
        d = dec_by.loc[r.request_id]
        cands = by_course.get(r.course)
        if cands is None:
            continue
        other = stud_meets.get(r.student)
        if other is not None:
            other = other[~other["course"].isin({r.course, r.cross_listed_as})]
        labelled = d.outcome in {
            "placed_requested",
            "placed_alternative",
            "placed_new_section",
            "rejected",
            "not_placed",
        }
        if d.outcome in ("placed_requested", "placed_alternative") and d.placed_crn not in set(
            cands.crn
        ):
            labelled = (
                False  # placed in a CRN this course's schedule does not list (typo, other course)
            )
        for s in list(cands.itertuples()) + [None]:
            crn = s.crn if s is not None else "NEW"
            clash = None
            if s is not None and other is not None:
                mine = meet_by_crn.get(crn, [])
                clash = sum(
                    nz.overlap_minutes(m, (o.days, o.start_minute, o.end_minute))
                    for m in mine
                    for o in other.itertuples()
                )
            demand = earlier.count(crn, r.request_id) if s is not None else None
            if labelled:
                label = int(
                    d.outcome != "rejected"
                    and d.outcome != "not_placed"
                    and (
                        (crn == "NEW" and d.placed_in_new_section)
                        or (crn != "NEW" and not d.placed_in_new_section and crn == d.placed_crn)
                    )
                )
            else:
                label = None
            rows.append(
                {
                    "request_id": r.request_id,
                    "term_code": r.term_code,
                    "term_type": r.term_type,
                    "student": r.student,
                    "course": r.course,
                    "candidate_crn": crn,
                    "is_new_section_option": s is None,
                    # request / student features
                    "major": r.major,
                    "class_level": r.class_level,
                    "error_type": r.error_type,
                    "has_petition": r.has_petition,
                    "is_lab": r.is_lab,
                    "is_cross_listed": bool(r.cross_listed_as),
                    "course_level": (nz.course_number(r.course) or 0) // 100 * 100,
                    "hours_since_form_open": r.hours_since_form_open,
                    "requests_this_term": r.requests_this_term,
                    "has_student_note": r.has_student_note,
                    "note_time_conflict": r.note_time_conflict,
                    "note_graduating": r.note_graduating,
                    "note_focus_area": r.note_focus_area,
                    # candidate features
                    "is_requested_section": crn == r.requested_crn,
                    "section": None if s is None else s.section,
                    "days": None if s is None else s.days,
                    "start_minute": None if s is None else s.start_minute,
                    "duration": None if s is None else s.duration,
                    "capacity": None if s is None else s.capacity,
                    "room_capacity": None if s is None else s.room_capacity,
                    "room_slack": None if s is None else s.room_slack,
                    "instructor": None if s is None else s.instructor,
                    "sections_of_course": len(cands),
                    "earlier_requests_for_section": demand,
                    "demand_pressure": (demand / s.capacity)
                    if s is not None and s.capacity
                    else None,
                    "clash_minutes": clash,
                    "student_in_schedule_file": other is not None,
                    # label
                    "label": label,
                    "label_source": d.label_source,
                    "label_confidence": d.label_confidence,
                    "train_default": bool(d.train_default),
                }
            )
    return pd.DataFrame(rows)


class EarlierRequests:
    """How many requests for a CRN were submitted before a given request (leakage rule 3)."""

    def __init__(self, req: pd.DataFrame):
        ordered = req.sort_values("start_time", na_position="last").reset_index(drop=True)
        self.pos = {rid: i for i, rid in enumerate(ordered["request_id"])}
        self.by_crn: dict[str, list[int]] = {}
        for i, crn in enumerate(ordered["requested_crn"]):
            if crn:
                self.by_crn.setdefault(crn, []).append(i)

    def count(self, crn: str, request_id: str) -> int:
        return bisect.bisect_left(self.by_crn.get(crn, []), self.pos[request_id])

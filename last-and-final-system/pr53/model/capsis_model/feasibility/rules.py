"""The twelve feasibility rules of SCRUM-13, one function each.

Each rule answers one question about one option and returns an Outcome:
  ok=True   the condition holds
  ok=False  the condition is broken (the engine turns this into FAIL or WARN by mode)
  ok=None   the rule cannot decide: `missing` names the data it needs
A rule that does not apply to the option type is not called (see APPLIES_TO in engine.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Config
from .types import (
    NEW,
    SEAT,
    SWAP,
    Meeting,
    Option,
    Request,
    Section,
    TermData,
    person_key,
    room_key,
)


@dataclass(frozen=True)
class Outcome:
    ok: bool | None
    detail: str = ""
    missing: tuple[str, ...] = ()


def _held(request: Request) -> tuple[Section, ...]:
    return request.student.registrations


def _override(request: Request, cfg: Config, rule: str, codes: frozenset[str] | None = None) -> str | None:
    """The override code (held before the request) that satisfies `rule` for this course."""
    allowed = cfg.overrides_satisfy.get(rule, frozenset()) if codes is None else codes
    for code, course in request.student.overrides:
        if code.upper() in allowed and (course in request.codes or course == request.requested_crn):
            return code.upper()
    return None


def _after(request: Request, option: Option) -> list[Section]:
    """The student's OTHER sections once the option is applied.

    Removes: the section being replaced (a switch), every section of the requested course
    (a student switching sections never clashes with the section they leave, and in a final
    schedule that section may be the post-decision placement itself), and swapped-from sections.
    Adds: swapped-to sections.
    """
    gone = {option.replaces} | {sw.from_crn for sw in option.swaps}
    keep = [
        s for s in _held(request) if s.crn not in gone and not (s.codes & request.codes)
    ]
    return keep + [sw.to for sw in option.swaps]


def _clash(a: Meeting, b: Meeting, back_to_back: bool) -> bool:
    if a.overlaps(b):
        return True
    if back_to_back or not (a.timed and b.timed) or not (set(a.days) & set(b.days)):
        return False
    return a.end == b.start or b.end == a.start  # touching counts when back-to-back is off


# --- R1 ------------------------------------------------------------------------------------


def r1_course_match(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if not request.codes:
        return Outcome(None, f"Requested course '{request.course}' is not a course code",
                       ("valid course code on the request",))
    section = option.section
    if request.codes & section.codes:
        via = "" if request.codes & frozenset({section.course}) else " (cross-listed)"
        return Outcome(True, f"{section.label()} is {request.course}{via}")
    return Outcome(False, f"{section.label()} is not a section of {request.course}")


# --- R2 ------------------------------------------------------------------------------------


def r2_not_registered(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if request.student.registrations_source != "request_time":
        return Outcome(None, "Registrations at request time are unknown "
                       f"(only the {request.student.registrations_source.replace('_', ' ')})",
                       ("student registrations at request time",))
    held = [s for s in _held(request) if s.codes & request.codes]
    if not held:
        return Outcome(True, f"Not registered in {request.course}")
    current = held[0]
    if option.replaces and option.replaces == current.crn and option.section.crn != current.crn:
        return Outcome(True, f"Switch from {current.label()} to {option.section.label()}")
    return Outcome(False, f"Already registered in {current.label()}")


# --- R3 ------------------------------------------------------------------------------------


def r3_prerequisites(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if code := _override(request, cfg, "R3"):
        return Outcome(True, f"{code} override held")
    if request.petition_approved and "R3" in cfg.petition_satisfies:
        return Outcome(True, "Approved petition")
    if term.prereqs is None:
        return Outcome(None, "Prerequisite table not loaded", ("course_prereqs",))
    needs = [pair for code in request.codes for pair in term.prereqs.get(code, ())]
    if not needs:
        return Outcome(True, f"{request.course} has no prerequisites")
    passed = request.student.passed_courses
    registered = {c for s in _after(request, option) for c in s.codes}
    unmet, unknown = [], []
    for required, kind in needs:
        if passed is not None and required in passed:
            continue
        if kind == "co" and required in registered:
            continue
        if passed is None:
            unknown.append(required)
        else:
            unmet.append(f"{required} ({'corequisite' if kind == 'co' else 'prerequisite'})")
    if unmet:
        return Outcome(False, "Not met: " + ", ".join(unmet))
    if unknown:
        return Outcome(None, "Course history needed for " + ", ".join(unknown),
                       ("student course history",))
    return Outcome(True, "Prerequisites and corequisites met")


# --- R4 ------------------------------------------------------------------------------------


def r4_restrictions(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if term.section_restrictions is None:
        return Outcome(None, "Section restriction table not loaded", ("section_restrictions",))
    crn = option.section.crn
    rule = term.section_restrictions.get(crn) if crn else None
    if rule is None:
        return Outcome(True, "No restriction on this section")
    s = request.student
    checks = [
        ("major", rule.allowed_majors, s.major, "EA_MJR", cfg.same_major),
        ("class", rule.allowed_classes, s.class_code, "EA_CLS", cfg.same_class),
        ("level", rule.allowed_levels, s.level, "EA_LV",
         lambda a, b: a is not None and b is not None and a.upper() == b.upper()),
    ]
    broken, unknown = [], []
    for what, allowed, value, override, same in checks:
        if allowed is None:
            continue
        if any(same(value, a) for a in allowed):
            continue
        if _override(request, cfg, "R4", frozenset({override}) & cfg.overrides_satisfy["R4"]):
            continue
        if value is None:
            unknown.append(f"student {what}")
        else:
            broken.append(f"{what} {value} not in {', '.join(sorted(allowed))}")
    if broken:
        return Outcome(False, f"{option.section.label()} restricted: " + "; ".join(broken))
    if unknown:
        return Outcome(None, "Restriction needs " + ", ".join(unknown), tuple(unknown))
    return Outcome(True, "Allowed by the section's restrictions")


# --- R5 ------------------------------------------------------------------------------------


def r5_time_conflict(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if request.student.registrations_source == "unknown":
        return Outcome(None, "The student's timetable is unknown", ("student registrations",))
    back_to_back = cfg.params["R5"].get("allow_back_to_back", True)
    placed = [option.section] + [sw.to for sw in option.swaps]
    others = _after(request, option)
    untimed = {
        s.label() for s in placed + others
        if not s.meetings or any(not m.timed for m in s.meetings)
    }
    for i, p in enumerate(placed):
        # Each placed section against everything the student keeps, and against the other
        # placed sections (a SWAP target must not clash with the requested section).
        against = [o for o in others if o.crn != p.crn]
        against += [q for q in placed[i + 1:] if q.crn != p.crn]
        for m in p.meetings:
            if not m.timed:
                untimed.add(p.label())
                continue
            for o in against:
                for n in o.meetings:
                    if not n.timed:
                        untimed.add(o.label())
                    elif _clash(m, n, back_to_back):
                        return Outcome(False, f"{m.label()} of {p.label()} overlaps "
                                              f"{n.label()} of {o.label()}")
        if not p.meetings:
            untimed.add(p.label())
    if untimed:
        return Outcome(None, "Meeting times unknown for " + ", ".join(sorted(untimed)),
                       ("meeting times",))
    return Outcome(True, "No time conflict")


# --- R6 ------------------------------------------------------------------------------------


def r6_free_seat(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    needs = [option.section] + [sw.to for sw in option.swaps]
    override = _override(request, cfg, "R6")
    notes, missing = [], set()
    for i, s in enumerate(needs):
        if i == 0 and override:
            notes.append(f"{override} override for {s.label()}")
            continue
        cap, enrol = s.capacity_at_request, s.enrollment_at_request
        if cap is None or enrol is None:
            if cap is None:
                missing.add("section capacity at request time")
            if enrol is None:
                missing.add("section enrolment at request time")
            continue
        if enrol >= cap:
            return Outcome(False, f"{s.label()} full at request time: {enrol}/{cap}")
        notes.append(f"{s.label()}: {cap - enrol} free")
    if missing:
        return Outcome(None, "Seats at request time unknown (post-decision enrolment is never "
                       "used)", tuple(sorted(missing)))
    return Outcome(True, "; ".join(notes))


# --- R7 ------------------------------------------------------------------------------------


def r7_seat_limit(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    s, n = option.section, option.extra_seats
    if n <= 0:
        return Outcome(False, "A SEAT option must add at least one seat")
    if s.capacity_at_request is None:
        return Outcome(None, f"Capacity of {s.label()} unknown",
                       ("section capacity at request time",))
    default = s.capacity_at_request + cfg.params["R7"].get("default_max_extra_seats", 0)
    missing: tuple[str, ...] = ()
    if term.approved_limits is None:
        limit, source, missing = default, "default limit (approved limits not loaded)", (
            "approved_limits",)
    elif s.crn in term.approved_limits:
        limit, source = term.approved_limits[s.crn], "approved limit"
    else:
        limit, source = default, "default limit"
    new_cap = s.capacity_at_request + n
    if new_cap > limit:
        return Outcome(False, f"{s.label()}: cap {s.capacity_at_request} + {n} = {new_cap} > "
                              f"{limit} ({source})", missing)
    return Outcome(True, f"{s.label()}: {new_cap} <= {limit} ({source})", missing)


# --- R8 ------------------------------------------------------------------------------------


def _room_capacity(room: str, section: Section, term: TermData, cfg: Config) -> int | None:
    rooms = {room_key(k, cfg.room_aliases): v for k, v in term.room_capacity.items()}
    if room in rooms:
        return rooms[room]
    if room_key(section.room, cfg.room_aliases) == room:
        return section.room_capacity
    return None


def r8_room_capacity(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if option.kind == SEAT:
        targets = {option.section.crn: (option.section, option.extra_seats)}
    elif option.kind == NEW:
        targets = {None: (option.section, 0)}
    else:  # SWAP: each moved-to section gains this student
        targets = {sw.to.crn: (sw.to, 1) for sw in option.swaps}
    missing, notes = set(), []
    for section, delta in targets.values():
        for m in section.meetings:
            room = room_key(m.room or section.room, cfg.room_aliases)
            if room is None:
                missing.add(f"room of {section.label()}")
                continue
            cap = _room_capacity(room, section, term, cfg)
            if cap is None:
                missing.add(f"capacity of room {room}")
                continue
            # Everyone in the room at that slot: combined and cross-listed sections share it.
            sharing = {section.crn: section}
            for other in term.sections.values():
                if other.crn in sharing:
                    continue
                for n in other.meetings:
                    if room_key(n.room or other.room, cfg.room_aliases) == room and m.overlaps(n):
                        sharing[other.crn] = other
                        break
            total, unknown = 0, []
            for crn, s in sharing.items():
                size = s.enrollment_at_request
                if crn is None:  # a NEW section: its planned size is its cap
                    size = s.capacity_at_request
                if size is None:
                    unknown.append(s.label())
                    continue
                total += size + (delta if crn == section.crn else 0)
            if unknown:
                missing.add("enrolment at request time of " + ", ".join(unknown))
                continue
            if total > cap:
                return Outcome(False, f"{room} at {m.label()}: {total} > {cap} seats")
            notes.append(f"{room}: {total}/{cap}")
    if missing:
        return Outcome(None, "Room capacity cannot be checked", tuple(sorted(missing)))
    return Outcome(True, "; ".join(notes) or "No room to check")


# --- R9 ------------------------------------------------------------------------------------


def r9_room_free(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    new = option.section
    if not new.meetings:
        return Outcome(None, "The new section has no meeting time", ("new section time",))
    for m in new.meetings:
        room = room_key(m.room or new.room, cfg.room_aliases)
        if room is None:
            return Outcome(None, "The new section has no room", ("new section room",))
        for other in term.sections.values():
            for n in other.meetings:
                if room_key(n.room or other.room, cfg.room_aliases) == room and m.overlaps(n):
                    return Outcome(False, f"{room} at {m.label()} is used by {other.label()}")
    return Outcome(True, "No EECE booking in that room and slot",
                   ("other departments' room bookings",))


# --- R10 -----------------------------------------------------------------------------------


def r10_instructor(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    new = option.section
    who = person_key(new.instructor)
    if who is None:
        return Outcome(None, "The new section has no instructor", ("instructor of new section",))
    if who in cfg.placeholder_instructors:
        return Outcome(None, f"'{new.instructor}' is a placeholder, not a person",
                       ("real instructor name",))
    teaching = [s for s in term.sections.values() if person_key(s.instructor) == who]
    for m in new.meetings:
        for s in teaching:
            for n in s.meetings:
                if m.overlaps(n):
                    return Outcome(False, f"{new.instructor} teaches {s.label()} at {n.label()}")
    if term.instructor_availability is None:
        return Outcome(None, f"No clash in {new.instructor}'s EECE timetable",
                       ("instructor_availability",))
    avail = {person_key(k): v for k, v in term.instructor_availability.items()}.get(who)
    if avail is None:
        return Outcome(None, f"No availability recorded for {new.instructor}",
                       (f"availability of {new.instructor}",))
    for m in new.meetings:
        inside = any(
            set(m.days) <= set(w.days) and w.start <= m.start and m.end <= w.end
            for w in avail.windows if w.timed and m.timed
        )
        if not inside:
            return Outcome(False, f"{new.instructor} is not available {m.label()}")
    if avail.max_sections is not None and len(teaching) + 1 > avail.max_sections:
        return Outcome(False, f"{new.instructor} would teach {len(teaching) + 1} sections "
                              f"(limit {avail.max_sections})")
    return Outcome(True, f"{new.instructor} is available")


# --- R11 -----------------------------------------------------------------------------------


def r11_allowed_changes(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    if option.kind not in cfg.option_types:
        return Outcome(False, f"{option.kind} options are not allowed by the config")
    if option.moves_other_students and not cfg.move_non_requesting_students:
        return Outcome(False, "Moves a student who did not submit a request")
    if option.kind == SWAP:
        if not option.swaps:
            return Outcome(False, "A SWAP option must move one section")
        if len(option.swaps) > cfg.max_swaps_per_student:
            return Outcome(False, f"{len(option.swaps)} swaps > limit "
                                  f"{cfg.max_swaps_per_student}")
        held = {s.crn: s for s in _held(request)}
        for sw in option.swaps:
            frm = held.get(sw.from_crn)
            if frm is None:
                if request.student.registrations_source == "unknown":
                    return Outcome(None, "The student's registrations are unknown",
                                   ("student registrations",))
                return Outcome(False, f"The student does not hold CRN {sw.from_crn} (no drops "
                                      "or substitutions)")
            if frm.codes & request.codes:
                return Outcome(False, "A SWAP must move another course, not the requested one")
            if not (frm.codes & sw.to.codes):
                return Outcome(False, f"{frm.label()} -> {sw.to.label()} changes the course")
            if sw.to.crn == frm.crn:
                return Outcome(False, f"{frm.label()} -> same section")
        return Outcome(True, "; ".join(f"Move {held[sw.from_crn].label()} -> {sw.to.label()}"
                                       for sw in option.swaps))
    if option.kind == NEW and cfg.new_section_is_advisory:
        return Outcome(True, "Advisory: staff must approve the room and instructor")
    return Outcome(True, f"{option.kind} is an allowed change")


# --- R12 -----------------------------------------------------------------------------------


def r12_credit_limit(request: Request, option: Option, term: TermData, cfg: Config) -> Outcome:
    s = request.student
    if s.overload_approved:
        return Outcome(True, "Overload approved")
    missing = []
    if s.registrations_source == "unknown":
        missing.append("student registrations")
    if term.credit_limits is None:
        missing.append("credit_limits")
    if term.course_credits is None:
        missing.append("course_credits")
    if missing:
        return Outcome(None, "Credit limits or course credits not loaded", tuple(missing))
    limit = next((v for k, v in term.credit_limits.items() if cfg.same_class(k, s.class_code)), None)
    if limit is None:
        return Outcome(None, f"No credit limit for class {s.class_code}",
                       (f"credit limit for class {s.class_code}",))

    def credits(section: Section):
        for code in sorted(section.codes):
            if code in term.course_credits:
                return term.course_credits[code]
        return section.credits

    unknown, total = [], 0.0
    for sec in _after(request, option) + [option.section]:
        c = credits(sec)
        if c is None:
            unknown.append(sec.course)
        else:
            total += c
    if unknown:
        return Outcome(None, "Credits unknown for " + ", ".join(sorted(set(unknown))),
                       ("course credits for " + ", ".join(sorted(set(unknown))),))
    if total > limit:
        return Outcome(False, f"{total:g} credits > limit {limit:g} for {s.class_code}")
    return Outcome(True, f"{total:g} <= {limit:g} credits")

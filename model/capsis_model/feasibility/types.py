"""Plain data the rules read. No Django and no pandas, so the web app and the model can share it.

Every field is what was known WHEN THE REQUEST ARRIVED. Anything decided afterwards (final
schedules, post-decision enrolment, overrides granted later) must not be put here, or the
rules would check the model against the answer (SCRUM-8 leakage rules).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Option types the generator creates (SCRUM-13 §1).
REQ, ALT, SWAP, SEAT, NEW = "REQ", "ALT", "SWAP", "SEAT", "NEW"
OPTION_TYPES = (REQ, ALT, SWAP, SEAT, NEW)

# Results.
PASS, FAIL, WARN, SKIP = "PASS", "FAIL", "WARN", "SKIP"

# Subject, number, then EITHER a spelled-out component word ("lab", "r"/"rec"/"recitation")
# OR a one-letter suffix that is part of the code (321L, 503Q). The word is tried first so
# "EECE 321 lab" keeps its lab marker and "EECE 230 r" (recitation) maps to EECE 230.
_CODE = re.compile(
    r"\b([A-Za-z]{3,4})\s*-?\s*(\d{3})(?:\s+(lab|recitation|rec|r)\b|\s*([A-Za-z])\b)?",
    re.IGNORECASE,
)


def course_codes(value: str | None) -> frozenset[str]:
    """Every course code named in a cell, normalised like the pipeline does.

    'eece321l' -> {'EECE 321L'};  'EECE 321 lab' -> {'EECE 321L'};  'EECE 230 r' -> {'EECE 230'}
    'EECE 661/MECH 641' -> {'EECE 661', 'MECH 641'}.  A one-letter suffix is part of the code
    (321L is the lab, a different course from 321; 503Q is its own course).
    """
    out = set()
    for subj, num, word, letter in _CODE.findall(value or ""):
        letter = "L" if word.lower() == "lab" else letter.upper()
        out.add(f"{subj.upper()} {num}{letter}")
    return frozenset(out)


def room_key(room: str | None, aliases: dict[str, str] | None = None) -> str | None:
    """'bectha  204' -> 'BECHTA 204' (with the BECTHA alias). Rooms must match before summing."""
    if not room or not str(room).strip():
        return None
    key = " ".join(str(room).upper().split())
    for wrong, right in (aliases or {}).items():
        if key == wrong or key.startswith(wrong + " "):
            key = right + key[len(wrong) :]
    return key


def person_key(name: str | None) -> str | None:
    return " ".join(str(name).lower().split()) if name and str(name).strip() else None


@dataclass(frozen=True)
class Meeting:
    """One weekly meeting of a section: lecture, recitation, lab or experiential learning."""

    days: str  # MTWRFSU, R = Thursday
    start: int | None  # minutes after midnight; None = time not parseable
    end: int | None
    component: str = "lecture"
    room: str | None = None

    @property
    def timed(self) -> bool:
        return bool(self.days) and self.start is not None and self.end is not None

    def overlaps(self, other: Meeting) -> bool:
        """Same day and the intervals intersect. Back-to-back (8:50 then 9:00) is not a clash."""
        if not (self.timed and other.timed):
            return False
        return bool(set(self.days) & set(other.days)) and (
            self.start < other.end and other.start < self.end
        )

    def label(self) -> str:
        if not self.timed:
            return f"{self.component} (time unknown)"

        def t(m):
            return f"{m // 60}:{m % 60:02d}"

        return f"{self.component} {self.days} {t(self.start)}-{t(self.end)}"


@dataclass(frozen=True)
class Section:
    crn: str | None  # None for a proposed NEW section
    course: str
    meetings: tuple[Meeting, ...] = ()
    cross_listed_as: str | None = None
    number: str | None = None
    capacity_at_request: int | None = None  # cap when the request arrived (never post-decision)
    enrollment_at_request: int | None = None  # students registered when the request arrived
    room: str | None = None
    room_capacity: int | None = None  # as written in the timetable; the rooms table wins
    instructor: str | None = None
    credits: float | None = None

    @property
    def codes(self) -> frozenset[str]:
        """The course and any cross-listed equivalent."""
        return course_codes(self.course) | course_codes(self.cross_listed_as)

    def label(self) -> str:
        sec = f" sec {self.number}" if self.number else ""
        crn = f" ({self.crn})" if self.crn else " (new)"
        return f"{self.course}{sec}{crn}"


@dataclass(frozen=True)
class Student:
    id: str  # pseudonym
    major: str | None = None
    class_code: str | None = None  # E1-E4, GR, PhD
    level: str | None = None  # UG / GR, for level restrictions
    registrations: tuple[Section, ...] = ()
    # Where `registrations` came from: "request_time" (trusted for R2), "final_schedule"
    # (post-decision: usable for clash checks once the requested course is removed, not for R2),
    # or "unknown".
    registrations_source: str = "request_time"
    overrides: frozenset[tuple[str, str]] = frozenset()  # (code, course) granted BEFORE the request
    passed_courses: frozenset[str] | None = None  # None = transcript not available
    overload_approved: bool = False


@dataclass(frozen=True)
class Request:
    id: str
    student: Student
    course: str
    requested_crn: str | None = None
    has_petition: bool = False
    petition_approved: bool = False  # official evidence, distinct from student submission

    @property
    def codes(self) -> frozenset[str]:
        return course_codes(self.course)


@dataclass(frozen=True)
class Swap:
    """Move the student's section `from_crn` of another course to `to` (same course)."""

    from_crn: str
    to: Section


@dataclass(frozen=True)
class Option:
    kind: str  # REQ, ALT, SWAP, SEAT or NEW
    section: Section  # where the student would be placed (the new section for NEW)
    replaces: str | None = None  # CRN of the student's current section of this course (a switch)
    swaps: tuple[Swap, ...] = ()
    extra_seats: int = 0  # SEAT: seats added to `section`
    moves_other_students: bool = False  # would the option move a student who did not ask?


@dataclass(frozen=True)
class Restriction:
    allowed_majors: frozenset[str] | None = None  # None = no restriction of that kind
    allowed_classes: frozenset[str] | None = None
    allowed_levels: frozenset[str] | None = None


@dataclass(frozen=True)
class Availability:
    windows: tuple[Meeting, ...] = ()  # when the instructor can teach
    max_sections: int | None = None


@dataclass
class TermData:
    """Everything about the term the rules may look up. A table left as None is MISSING data:
    rules that need it report WARN and name it instead of guessing."""

    sections: dict[str, Section] = field(default_factory=dict)
    room_capacity: dict[str, int] = field(default_factory=dict)  # rooms file (authoritative)
    prereqs: dict[str, tuple[tuple[str, str], ...]] | None = None  # course -> ((required, pre|co),)
    section_restrictions: dict[str, Restriction] | None = None  # crn -> restriction
    approved_limits: dict[str, int] | None = None  # crn -> approved max cap
    instructor_availability: dict[str, Availability] | None = None
    credit_limits: dict[str, float] | None = None  # class code -> max credits
    course_credits: dict[str, float] | None = None  # course -> credits


@dataclass(frozen=True)
class RuleResult:
    rule: str  # "R1" .. "R12"
    name: str
    status: str  # PASS, FAIL, WARN or SKIP
    mode: str  # hard, warn or off (from the config)
    detail: str = ""
    missing: tuple[str, ...] = ()  # data that would let the rule decide (or decide fully)
    # True when the rule was checked and its condition is broken, whatever the mode. A warn-mode
    # rule keeps the option (status WARN) but the violation still counts for V_acad.
    violated: bool = False

    @property
    def failed(self) -> bool:
        return self.status == FAIL

    @property
    def unchecked(self) -> bool:
        """The rule ran but could not decide because data is missing."""
        return self.status == WARN and not self.violated and bool(self.missing)

"""Hard feasibility rules applied BEFORE scoring (SCRUM-13 decision).

An option that fails a hard rule is discarded and never shown to staff as a suggestion.
Implemented so far:
  R1  the option is a section of the requested course (via Request.candidate_sections)
  R5  no time clash with the student's other current sections; back-to-back is allowed
The remaining rules (R2-R4, R6-R12) need department data and arrive in later sprints.
"""

from dataclasses import dataclass

from core.models import Request, Section


@dataclass
class Rejected:
    section: Section
    rule: str
    detail: str


def other_current_sections(request: Request) -> list[Section]:
    """The student's sections this term, minus the requested course (they would leave it).

    Removing the requested course follows the SCRUM-8 leakage rule (4) and lets a student
    switch sections of the same course without the old section counting as a clash.
    """
    return list(
        request.student.current_sections.filter(term_id=request.term_id).exclude(
            course_id=request.course_id
        )
    )


def check_options(
    request: Request, candidates: list[Section]
) -> tuple[list[Section], list[Rejected]]:
    """Split candidates into feasible sections and rejected ones (with the failing rule)."""
    current = other_current_sections(request)
    feasible, rejected = [], []
    for section in candidates:
        if section.course_id != request.course_id:
            rejected.append(Rejected(section, "R1", "Not a section of the requested course"))
            continue
        clash = sum(section.overlaps(other) for other in current)
        if clash:
            rejected.append(
                Rejected(section, "R5", f"Time conflict: {clash} minutes per week")
            )
            continue
        feasible.append(section)
    return feasible, rejected

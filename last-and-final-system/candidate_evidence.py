"""Describe seat and timetable evidence without allocating or assuming approval."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RoomEvidence:
    meeting: str
    remaining: int | None


@dataclass(frozen=True)
class SeatEvidence:
    capacity: int | None
    enrollment: int | None
    rooms: tuple[RoomEvidence, ...]
    authorized_maximum: int | None = None


def assess_seat(evidence: SeatEvidence) -> dict:
    """Report one section's evidence; never convert room space into approval."""
    numeric = [evidence.capacity, evidence.enrollment, evidence.authorized_maximum]
    numeric += [r.remaining for r in evidence.rooms]
    if any(x is not None and (type(x) is not int or x < 0) for x in numeric):
        raise ValueError("Seat counts must be nonnegative whole numbers or unknown")
    if evidence.capacity is None or evidence.enrollment is None:
        return {"status": "unknown", "reason": "section capacity or enrollment missing"}
    if not evidence.rooms or any(r.remaining is None for r in evidence.rooms):
        return {"status": "unknown", "reason": "room availability missing for a meeting"}
    if any(r.remaining == 0 for r in evidence.rooms):
        return {"status": "no_room_seat", "reason": "a required meeting has no room seat"}
    if evidence.enrollment < evidence.capacity:
        return {"status": "seat_within_section_capacity", "reason": "section and rooms have space"}
    if evidence.authorized_maximum is None:
        return {"status": "capacity_increase_needs_review", "reason": "room space exists; expansion authority unknown"}
    if evidence.enrollment >= evidence.authorized_maximum:
        return {"status": "capacity_increase_needs_review", "reason": "room space exists; existing authorization is insufficient"}
    return {"status": "authorized_expansion_possible", "reason": "room space and authorized expansion exist"}


def assess_conflicts(conflicting_crns):
    """Explain known clashes without blocking placement or proposing a drop."""
    conflicts = sorted(set(conflicting_crns))
    return {"conflicting_crns": conflicts, "is_advisory": True,
            "student_action_needed": bool(conflicts)}

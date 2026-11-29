import pytest

from candidate_evidence import RoomEvidence, SeatEvidence, assess_conflicts, assess_seat


def test_full_section_room_space_does_not_create_approval():
    full = SeatEvidence(30, 30, (RoomEvidence("lecture", 3),), None)
    assert assess_seat(full)["status"] == "capacity_increase_needs_review"
    approved = SeatEvidence(30, 30, (RoomEvidence("lecture", 3),), 32)
    assert assess_seat(approved)["status"] == "authorized_expansion_possible"


def test_every_room_is_checked_and_unknown_is_not_a_seat():
    lab_full = SeatEvidence(30, 30, (RoomEvidence("lecture", 5), RoomEvidence("lab", 0)), 32)
    assert assess_seat(lab_full)["status"] == "no_room_seat"
    unknown = SeatEvidence(30, 30, (RoomEvidence("lecture", None),), 32)
    assert assess_seat(unknown)["status"] == "unknown"


def test_clashes_are_advisory_without_assuming_a_drop():
    result = assess_conflicts(["10001", "10002"])
    assert result["conflicting_crns"] == ["10001", "10002"]
    assert result["is_advisory"] and result["student_action_needed"]
    assert "proposed_drops" not in result

"""Synthetic contract tests for released-tree section allocation."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from allocate_released_tree import ARTIFACT, AllocationError, allocate_tree_sections


@pytest.fixture
def artifact():
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def features(artifact, prediction="another section"):
    row = {key: "" for key in artifact["input_columns"]}
    if prediction == "another section":
        row.update(course_unmet_room=0, sections_of_course=1,
                   asked_section_registered_requesters=10, n_clash_free_options=2)
    elif prediction == "requested section":
        row.update(course_unmet_room=0, sections_of_course=1,
                   asked_section_registered_requesters=0, asked_room_seats_left_at_open=10)
    elif prediction == "rejected":
        row.update(course_unmet_room=10, asked_room_seats_left_at_open=10,
                   class_level=2, submit_rank=0.1)
    elif prediction == "new section":
        row.update(course_unmet_room=10, asked_room_seats_left_at_open=2,
                   asked_fill_rank=0.9, n_clash_free_options=2)
    return row


@pytest.fixture
def payload(artifact):
    return {
        "feature_rows": [{"student": "anon-1", "course": "X", "features": features(artifact)}],
        "snapshot": {
            "schema_version": 1, "evidence_status": "synthetic",
            "evidence_reference": "test", "complete_section_inventory": True,
            "request_kind": "new_course", "conflicts": [], "expansion_limits": {},
            "request_roster": [{"student": "anon-1", "course": "X"}],
            "resources": [
                {"id": crn, "remaining": 1, "extra_limit": 0, "balance_group": "X",
                 "occupied": 9, "capacity": 10} for crn in ("101", "102")
            ],
            "candidates": [
                {"id": crn, "student": "anon-1", "course": "X", "resources": {crn: 1},
                 "eligibility_verified": True, "timetable_verified": True,
                 "not_already_enrolled": True, "priority": 0, "value": 0,
                 "allowed": True, "requested": crn == "101"}
                for crn in ("101", "102")
            ],
        },
    }


def test_another_section_selects_specific_feasible_crn(payload, artifact):
    original = deepcopy(payload)
    report = allocate_tree_sections(payload, artifact)
    assert payload == original
    assert report["proposed_placements"][0]["section_crn"] == "102"
    assert report["proposed_placements"][0]["matches_tree_category"] is True
    assert report["allocation"]["solver"]["optimal"] is True


def test_unavailable_alternative_is_review_not_a_different_category(payload, artifact):
    payload["snapshot"]["resources"][1]["remaining"] = 0
    payload["snapshot"]["resources"][1]["occupied"] = 10
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"] == []
    assert report["allocation"]["department_review"]["requests"][0]["reason"] == "no_placement_proposed"


def test_rejection_is_routed_to_human_review(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "rejected")
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"] == []
    assert report["tree_rejection_review"][0]["reason"] == "tree_recommended_rejection"


def test_rejection_does_not_remove_a_preexisting_seat(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "rejected")
    snap = payload["snapshot"]
    snap["request_kind"] = "mixed_existing_sections"
    snap["resources"][0].update(remaining=0, occupied=10)
    for candidate in snap["candidates"]:
        candidate["not_already_enrolled"] = False
    snap["candidates"][0]["retains_existing"] = True
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"][0]["section_crn"] == "101"
    assert report["proposed_placements"][0]["matches_tree_category"] is False
    assert report["allocation"]["preserved_existing_access_count"] == 1
    assert len(report["tree_rejection_review"]) == 1


def test_unverified_candidate_is_not_accepted(payload, artifact):
    payload["snapshot"]["candidates"][1]["timetable_verified"] = False
    with pytest.raises(AllocationError, match="timetable_verified"):
        allocate_tree_sections(payload, artifact)


def test_cannot_guess_existing_crn(payload, artifact):
    payload["snapshot"]["resources"][1]["id"] = "unknown"
    with pytest.raises(AllocationError, match="positive CRNs"):
        allocate_tree_sections(payload, artifact)


def test_feature_rows_must_cover_the_complete_roster(payload, artifact):
    payload["feature_rows"] = []
    with pytest.raises(AllocationError, match="complete request roster"):
        allocate_tree_sections(payload, artifact)


def test_new_section_waits_for_staff_before_it_becomes_a_placement(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "new section")
    snap = payload["snapshot"]
    snap["resources"].append({"id": "proposed-X", "remaining": 0, "extra_limit": 1,
                              "extra_unit": 10, "balance_group": "X", "occupied": 0,
                              "capacity": 10, "opening": True})
    option = deepcopy(snap["candidates"][1])
    option.update(id="opening", resources={"proposed-X": 1}, requested=False,
                  timetable_verified=False)
    snap["candidates"].append(option)
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"] == []
    assert report["allocation"]["new_course_access_count"] == 0
    assert report["pending_new_section_requests"][0]["reason"] == "staff_confirmation_required"
    assert "professor" in report["pending_new_section_requests"][0]["required_details"]
    assert report["pending_new_sections"] == [{"course": "X", "status": "pending_staff_review",
                                                "requests_pending": 1,
                                                "unapproved_section_options": ["proposed-X"]}]


def approved_section_payload(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "new section")
    snap = payload["snapshot"]
    snap["resources"].append({"id": "103", "remaining": 10, "extra_limit": 0,
                              "balance_group": "X", "occupied": 0, "capacity": 10})
    option = deepcopy(snap["candidates"][1])
    option.update(id="approved", resources={"103": 1}, requested=False)
    snap["candidates"].append(option)
    payload["approved_new_sections"] = [{
        "crn": "103", "course": "X", "staff_approved": True, "instructor": "Instructor A",
        "days": "TR", "start_time": "10:00", "end_time": "11:15", "room": "Room A",
        "capacity": 10, "approval_reference": "synthetic approval",
    }]
    return payload


def test_staff_approved_section_with_complete_details_can_be_proposed(payload, artifact):
    report = allocate_tree_sections(approved_section_payload(payload, artifact), artifact)
    placement = report["proposed_placements"][0]
    assert placement["section_crn"] == "103"
    assert placement["proposed_kind"] == "new section"
    assert placement["status"] == "proposed_for_staff_review"
    assert placement["staff_approval_reference"] == "synthetic approval"
    assert report["pending_new_section_requests"] == []


@pytest.mark.parametrize("missing", ["instructor", "days", "start_time", "end_time", "room",
                                     "capacity", "approval_reference"])
def test_incomplete_new_section_approval_is_rejected(payload, artifact, missing):
    approved_section_payload(payload, artifact)
    del payload["approved_new_sections"][0][missing]
    with pytest.raises(AllocationError, match="missing|capacity"):
        allocate_tree_sections(payload, artifact)


def test_new_section_requires_explicit_staff_approval(payload, artifact):
    approved_section_payload(payload, artifact)
    payload["approved_new_sections"][0]["staff_approved"] = False
    with pytest.raises(AllocationError, match="explicit staff approval"):
        allocate_tree_sections(payload, artifact)


def test_approved_new_section_requires_student_timetable_check(payload, artifact):
    approved_section_payload(payload, artifact)
    payload["snapshot"]["candidates"][-1]["timetable_verified"] = False
    with pytest.raises(AllocationError, match="timetable_verified"):
        allocate_tree_sections(payload, artifact)


def test_approved_but_full_new_section_does_not_place_student(payload, artifact):
    approved_section_payload(payload, artifact)
    payload["snapshot"]["resources"][-1].update(occupied=10, remaining=0)
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"] == []
    assert report["pending_new_section_requests"][0]["reason"] == "no_feasible_approved_new_section"


def test_pending_opening_preserves_the_existing_seat(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "new section")
    snap = payload["snapshot"]
    snap["request_kind"] = "mixed_existing_sections"
    snap["resources"][0].update(remaining=0, occupied=10)
    for candidate in snap["candidates"]:
        candidate["not_already_enrolled"] = False
    snap["candidates"][0]["retains_existing"] = True
    snap["resources"].append({"id": "pending-opening", "remaining": 0, "extra_limit": 1,
                              "extra_unit": 10, "balance_group": "X", "occupied": 0,
                              "capacity": 10, "opening": True})
    pending = deepcopy(snap["candidates"][1])
    pending.update(id="pending", resources={"pending-opening": 1}, requested=False,
                   timetable_verified=False)
    snap["candidates"].append(pending)
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"][0]["section_crn"] == "101"
    assert report["proposed_placements"][0]["retains_existing"] is True
    assert report["allocation"]["preserved_existing_access_count"] == 1
    assert report["pending_new_section_requests"][0]["status"] == "pending_staff_review"


def test_rejects_approval_for_wrong_course_or_time(payload, artifact):
    approved_section_payload(payload, artifact)
    payload["approved_new_sections"][0]["course"] = "Y"
    with pytest.raises(AllocationError, match="confirmed resource"):
        allocate_tree_sections(payload, artifact)
    payload["approved_new_sections"][0].update(course="X", start_time="12:00", end_time="10:00")
    with pytest.raises(AllocationError, match="valid start and end"):
        allocate_tree_sections(payload, artifact)


def test_competing_students_do_not_get_the_same_last_seat(payload, artifact):
    snap = payload["snapshot"]
    second_feature = deepcopy(payload["feature_rows"][0])
    second_feature["student"] = "anon-2"
    payload["feature_rows"].append(second_feature)
    snap["request_roster"].append({"student": "anon-2", "course": "X"})
    for candidate in list(snap["candidates"]):
        other = deepcopy(candidate)
        other.update(id="second-" + candidate["id"], student="anon-2")
        snap["candidates"].append(other)
    report = allocate_tree_sections(payload, artifact)
    assert len(report["proposed_placements"]) == 1
    assert report["proposed_placements"][0]["section_crn"] == "102"
    assert len(report["allocation"]["department_review"]["requests"]) == 1


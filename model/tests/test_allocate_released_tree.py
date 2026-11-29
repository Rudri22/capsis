"""Synthetic contract tests for released-tree section allocation."""

import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from allocate_released_tree import (
    ARTIFACT,
    AllocationError,
    allocate_tree_sections,
    compare_tree_to_baseline,
)


@pytest.fixture
def artifact():
    return json.loads(ARTIFACT.read_text(encoding="utf-8"))


def features(artifact, prediction="another section"):
    row = {key: "" for key in artifact["input_columns"]}
    if prediction == "another section":
        row.update(course_unmet_room=-1, sections_of_course=3,
                   course_total_requests_per_seat=1 / 30, course_level=200,
                   asked_free_seats_at_open=1, asked_room_seats_left_at_open=1)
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
            "term_code": "demo",
            "request_kind": "new_course", "conflicts": [], "expansion_limits": {},
            "request_roster": [{"student": "anon-1", "course": "X",
                                "preference_type": "specific", "requested_crn": "101"}],
            "resources": [
                {"id": crn, "remaining": 1, "extra_limit": 0, "balance_group": "X",
                 "occupied": 9, "capacity": 10} for crn in ("101", "102")
            ] + [{"id": "199", "remaining": 0, "extra_limit": 0, "balance_group": "X",
                  "occupied": 10, "capacity": 10}],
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
    assert report["tree_recommendations"][0]["recommendation"] == "another section"
    assert payload["feature_rows"][0]["features"]["asked_free_seats_at_open"] == 1
    assert report["proposed_placements"][0]["matches_tree_category"] is True
    assert report["allocation"]["solver"]["optimal"] is True


@pytest.mark.parametrize("group", ["request_roster", "resources", "candidates", "feature_rows"])
def test_rejects_rows_tagged_with_another_term(payload, artifact, group):
    rows = payload[group] if group == "feature_rows" else payload["snapshot"][group]
    rows[0]["term_code"] = "another-semester"
    with pytest.raises(AllocationError, match="term_code conflicts"):
        allocate_tree_sections(payload, artifact)


def test_accepts_matching_term_tags_and_untagged_rows(payload, artifact):
    payload["snapshot"]["term_code"] = "202710"
    payload["snapshot"]["resources"][0]["term_code"] = 202710
    payload["feature_rows"][0]["term_code"] = "202710"
    result = allocate_tree_sections(payload, artifact)
    assert result["proposed_placements"]


def test_rejects_term_tag_without_snapshot_term(payload, artifact):
    del payload["snapshot"]["term_code"]
    payload["snapshot"]["candidates"][0]["term_code"] = "202710"
    with pytest.raises(AllocationError, match="snapshot term_code is required"):
        allocate_tree_sections(payload, artifact)


def test_rejects_department_reference_from_another_term(payload, artifact):
    payload["department_observed"] = {"term_code": "another-semester"}
    with pytest.raises(AllocationError, match="term_code conflicts"):
        allocate_tree_sections(payload, artifact)


def test_unavailable_alternative_falls_back_to_feasible_requested_section(payload, artifact):
    payload["snapshot"]["resources"][1]["remaining"] = 0
    payload["snapshot"]["resources"][1]["occupied"] = 10
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"][0]["section_crn"] == "101"
    assert report["proposed_placements"][0]["matches_tree_category"] is False
    assert report["allocation"]["new_course_access_count"] == 1


def test_balance_takes_precedence_over_tree_category(payload, artifact):
    payload["snapshot"]["resources"][0].update(occupied=8, remaining=2)
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"][0]["section_crn"] == "101"
    assert report["proposed_placements"][0]["matches_tree_category"] is False


def test_course_access_takes_precedence_over_both_students_preferred_category(payload, artifact):
    snap = payload["snapshot"]
    second = deepcopy(payload["feature_rows"][0])
    second["student"] = "anon-2"
    payload["feature_rows"].append(second)
    snap["request_roster"].append({"student": "anon-2", "course": "X",
                                  "preference_type": "specific", "requested_crn": "101"})
    for candidate in list(snap["candidates"]):
        other = deepcopy(candidate)
        other.update(id="second-" + candidate["id"], student="anon-2")
        snap["candidates"].append(other)
    report = allocate_tree_sections(payload, artifact)
    assert report["allocation"]["new_course_access_count"] == 2
    assert {r["section_crn"] for r in report["proposed_placements"]} == {"101", "102"}


def test_conflicting_requested_flag_is_rejected(payload, artifact):
    payload["snapshot"]["request_roster"][0]["requested_crn"] = "102"
    with pytest.raises(AllocationError, match="conflicts with the recorded requested CRN"):
        allocate_tree_sections(payload, artifact)


def test_recorded_crn_derives_requested_status_without_candidate_flag(payload, artifact):
    payload["snapshot"]["request_roster"][0]["requested_crn"] = "102"
    for candidate in payload["snapshot"]["candidates"]:
        del candidate["requested"]
    report = allocate_tree_sections(payload, artifact, use_tree_preference=False)
    placement = report["proposed_placements"][0]
    assert placement["section_crn"] == "102"
    assert placement["proposed_kind"] == "requested section"
    assert placement["requested_crn"] == "102"


def test_any_section_preference_is_not_an_exact_crn_match(payload, artifact):
    payload["snapshot"]["request_roster"][0].update(preference_type="any_section", requested_crn=None)
    for candidate in payload["snapshot"]["candidates"]:
        candidate["requested"] = False
    placement = allocate_tree_sections(payload, artifact)["proposed_placements"][0]
    assert placement["preference_type"] == "any_section"
    assert placement["matches_tree_category"] is None
    assert placement["proposed_kind"] == "existing section; preference any_section"
    course = compare_tree_to_baseline(payload, artifact)["tree_assisted"]["courses"][0]
    assert course["any_section_requests"] == 1
    assert course["proposed_any_section_accepted"] == 1
    assert course["proposed_exact_requested"] == 0


def test_unknown_preference_is_distinct_from_any_section(payload, artifact):
    payload["snapshot"]["request_roster"][0].update(preference_type="unknown", requested_crn=None)
    for candidate in payload["snapshot"]["candidates"]:
        candidate.pop("requested")
    placement = allocate_tree_sections(payload, artifact)["proposed_placements"][0]
    assert placement["preference_type"] == "unknown"
    assert placement["matches_tree_category"] is None


def test_reconstructed_data_requires_explicit_opt_in(payload, artifact):
    payload["snapshot"]["evidence_status"] = "reconstructed"
    with pytest.raises(AllocationError, match="reconstructed"):
        allocate_tree_sections(payload, artifact)
    report = allocate_tree_sections(payload, artifact, allow_reconstructed=True)
    assert report["allocation"]["input_evidence_status"] == "reconstructed"
    assert "not verified" in report["allocation"]["interpretation"]


def test_reconstructed_candidate_assessments_require_retrospective_opt_in(payload, artifact):
    payload["snapshot"]["evidence_status"] = "reconstructed"
    for candidate in payload["snapshot"]["candidates"]:
        candidate.pop("eligibility_verified")
        candidate.pop("timetable_verified")
        candidate["eligibility_assessed_in_reconstruction"] = True
        candidate["timetable_assessed_in_reconstruction"] = True
    with pytest.raises(AllocationError, match="reconstructed"):
        allocate_tree_sections(payload, artifact)
    report = allocate_tree_sections(payload, artifact, allow_reconstructed=True)
    assert report["allocation"]["input_evidence_status"] == "reconstructed"
    assert "not verified" in report["allocation"]["interpretation"]
    payload["snapshot"]["candidates"][0]["timetable_assessed_in_reconstruction"] = False
    with pytest.raises(AllocationError, match="timetable_verified"):
        allocate_tree_sections(payload, artifact, allow_reconstructed=True)
    payload["snapshot"]["candidates"][0]["timetable_assessed_in_reconstruction"] = True
    payload["snapshot"]["candidates"][0]["eligibility_verified"] = False
    with pytest.raises(AllocationError, match="eligibility_verified"):
        allocate_tree_sections(payload, artifact, allow_reconstructed=True)


def test_reconstructed_assessments_do_not_satisfy_verified_snapshots(payload, artifact):
    payload["snapshot"]["evidence_status"] = "verified_request_time"
    candidate = payload["snapshot"]["candidates"][0]
    candidate.pop("timetable_verified")
    candidate["timetable_assessed_in_reconstruction"] = True
    with pytest.raises(AllocationError, match="timetable_verified"):
        allocate_tree_sections(payload, artifact, allow_reconstructed=True)


def test_matched_comparison_reports_access_requested_and_section_fill(payload, artifact):
    original = deepcopy(payload)
    report = compare_tree_to_baseline(payload, artifact)
    assert payload == original
    assert report["term_code"] == "demo"
    assert report["comparison_status"] == "all_runs_proven_optimal"
    tree = report["tree_assisted"]["courses"][0]
    baseline = report["allocator_baseline"]["courses"][0]
    assert tree["requests"] == baseline["requests"] == 1
    assert tree["proposed_course_access"] == baseline["proposed_course_access"] == 1
    assert tree["proposed_exact_requested"] == 0
    assert baseline["proposed_exact_requested"] == 1
    assert tree["specific_crn_requests"] == baseline["specific_crn_requests"] == 1
    assert {x["resource"]: x["final_enrollment"] for x in tree["section_fills"]} == {
        "101": 9, "102": 10, "199": 10,
    }
    assert {x["resource"]: x["final_enrollment"] for x in baseline["section_fills"]} == {
        "101": 10, "102": 9, "199": 10,
    }
    assert "same tree-denial review gate" in report["interpretation"]


def test_allocator_only_baseline_does_not_apply_tree_denial(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "rejected")
    report = compare_tree_to_baseline(payload, artifact)
    assert report["tree_assisted"]["courses"][0]["proposed_course_access"] == 0
    assert report["allocator_baseline"]["courses"][0]["proposed_course_access"] == 0
    independent = report["allocator_only"]
    assert independent["courses"][0]["proposed_course_access"] == 1
    assert independent["courses"][0]["proposed_exact_requested"] == 1
    assert independent["details"]["tree_recommendations"] == []
    assert independent["details"]["tree_rejection_review"] == []
    assert independent["details"]["proposed_placements"][0]["matches_tree_category"] is None
    assert report["comparisons"]["category_preference_effect"]["shared_tree_denial_gate"] is True
    assert report["comparisons"]["full_tree_policy_vs_allocator_only"]["shared_tree_denial_gate"] is False


def test_allocator_only_requires_no_tree_model_or_prepared_features(payload):
    del payload["feature_rows"]
    report = allocate_tree_sections(payload, None, use_tree_preference=False, tree_gate=False)
    assert report["allocation"]["new_course_access_count"] == 1
    assert report["tree_recommendations"] == []


def test_comparison_includes_explicit_historical_department_reference(payload, artifact):
    payload["department_observed"] = {
        "source": "synthetic historical reference",
        "outcomes": [{"student": "anon-1", "course": "X", "status": "placed",
                      "section_crn": "102"}],
        "final_enrollment": {"101": 9, "102": 10, "199": 10},
    }
    report = compare_tree_to_baseline(payload, artifact)
    department = report["department_historical_reference"]
    assert department["status"] == "supplied_not_independently_verified"
    course = department["courses"][0]
    assert course["recorded_course_access"] == 1
    assert course["recorded_exact_requested"] == 0
    assert {x["resource"]: x["fill"] for x in course["section_fills"]} == {
        "101": 0.9, "102": 1.0, "199": 1.0,
    }


def test_historical_unknown_outcome_is_not_a_denial(payload, artifact):
    payload["department_observed"] = {
        "source": "synthetic incomplete record",
        "outcomes": [{"student": "anon-1", "course": "X", "status": "unknown",
                      "section_crn": None}],
        "final_enrollment": {"101": None, "102": 9, "199": 10},
    }
    course = compare_tree_to_baseline(payload, artifact)["department_historical_reference"]["courses"][0]
    assert course["unknown_outcome"] == 1
    assert course["recorded_no_placement"] == 0
    assert course["section_fills"][0]["fill"] is None


def test_historical_reference_requires_the_same_section_inventory(payload, artifact):
    payload["department_observed"] = {
        "source": "synthetic incomplete inventory",
        "outcomes": [{"student": "anon-1", "course": "X", "status": "unknown",
                      "section_crn": None}],
        "final_enrollment": {"101": 9},
    }
    with pytest.raises(AllocationError, match="same section inventory"):
        compare_tree_to_baseline(payload, artifact)


def test_course_comparison_requires_semester(payload, artifact):
    del payload["snapshot"]["term_code"]
    with pytest.raises(AllocationError, match="semester term_code"):
        compare_tree_to_baseline(payload, artifact)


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
    for resource in snap["resources"]:
        resource.update(remaining=0, occupied=10)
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
                                                "requests_with_existing_section_proposal": 0,
                                                "new_section_recommendations_under_review": 1,
                                                "unapproved_section_options": ["proposed-X"]}]


def test_new_section_recommendation_with_existing_seat_is_not_a_waiting_student(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "new section")
    report = allocate_tree_sections(payload, artifact)
    assert len(report["proposed_placements"]) == 1
    entry = report["pending_new_section_requests"][0]
    assert entry["status"] == "existing_section_proposed"
    assert entry["existing_proposed_crn"] == report["proposed_placements"][0]["section_crn"]
    summary = report["pending_new_sections"][0]
    assert summary["requests_pending"] == 0
    assert summary["requests_with_existing_section_proposal"] == 1
    assert summary["new_section_recommendations_under_review"] == 1


def test_new_section_recommendation_without_seat_is_waiting(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "new section")
    for resource in payload["snapshot"]["resources"]:
        resource.update(remaining=0, occupied=10)
    report = allocate_tree_sections(payload, artifact)
    assert report["proposed_placements"] == []
    assert report["pending_new_section_requests"][0]["status"] == "waiting_for_seat"
    summary = report["pending_new_sections"][0]
    assert summary["requests_pending"] == 1
    assert summary["requests_with_existing_section_proposal"] == 0


def approved_section_payload(payload, artifact):
    payload["feature_rows"][0]["features"] = features(artifact, "new section")
    snap = payload["snapshot"]
    for resource in snap["resources"]:
        resource.update(remaining=0, occupied=10)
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
    assert report["pending_new_section_requests"][0]["status"] == "existing_section_proposed"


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
    snap["resources"][0].update(occupied=10, remaining=0)
    second_feature = deepcopy(payload["feature_rows"][0])
    second_feature["student"] = "anon-2"
    payload["feature_rows"].append(second_feature)
    snap["request_roster"].append({"student": "anon-2", "course": "X",
                                  "preference_type": "specific", "requested_crn": "101"})
    for candidate in list(snap["candidates"]):
        other = deepcopy(candidate)
        other.update(id="second-" + candidate["id"], student="anon-2")
        snap["candidates"].append(other)
    report = allocate_tree_sections(payload, artifact)
    assert len(report["proposed_placements"]) == 1
    assert report["proposed_placements"][0]["section_crn"] == "102"
    assert len(report["allocation"]["department_review"]["requests"]) == 1



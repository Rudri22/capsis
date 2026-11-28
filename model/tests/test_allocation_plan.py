"""The experiment adapter must not turn incomplete facts into confirmed access."""

import json
from copy import deepcopy

import pytest

from capsis_model.allocation import AllocationError
from capsis_model.allocation_plan import AllocationConfig, run_snapshot, solve_snapshot


@pytest.fixture
def snapshot():
    return {
        "schema_version": 1,
        "evidence_status": "synthetic",
        "evidence_reference": "unit-test",
        "complete_section_inventory": True,
        "request_kind": "new_course",
        "resources": [
            {
                "id": "a",
                "remaining": 5,
                "extra_limit": 0,
                "balance_group": "X",
                "occupied": 5,
                "capacity": 10,
            },
            {
                "id": "b",
                "remaining": 6,
                "extra_limit": 0,
                "balance_group": "X",
                "occupied": 4,
                "capacity": 10,
            },
        ],
        "candidates": [
            {
                "id": key,
                "student": "student",
                "course": "X",
                "resources": {key: 1},
                "eligibility_verified": True,
                "timetable_verified": True,
                "not_already_enrolled": True,
                "priority": 0,
                "value": score,
                "allowed": True,
                "requested": key == "a",
            }
            for key, score in [("a", 1000), ("b", -1000)]
        ],
        "conflicts": [],
        "expansion_limits": {},
    }


def test_adapter_keeps_one_solver_and_does_not_filter_negative_scores(snapshot):
    assert solve_snapshot(snapshot)["selected_candidate_ids"] == ["b"]
    assert solve_snapshot(snapshot, AllocationConfig(objective_policy="legacy"))[
        "selected_candidate_ids"
    ] == ["a"]


def test_requested_section_can_use_balance_room_allowed_by_department(snapshot):
    snapshot.update(department_section_grants={"a": 1, "b": 0}, department_reference="recorded plan")
    report = solve_snapshot(snapshot)
    assert report["selected_candidate_ids"] == ["a"]
    course = report["solver"]["balance"][0]
    assert course["department_access"] == 1
    assert course["access_change"] == 0
    assert course["department_gap_pp"] == pytest.approx(20)
    assert course["gap_change_pp"] == pytest.approx(0)
    assert report["department_reference"] == "recorded plan"


def test_stricter_department_gap_blocks_requested_section(snapshot):
    snapshot.update(department_section_grants={"a": 0, "b": 1}, department_reference="recorded plan")
    report = solve_snapshot(snapshot)
    assert report["selected_candidate_ids"] == ["b"]
    assert report["solver"]["balance"][0]["final_gap_pp"] == 0


@pytest.fixture
def senior_snapshot(snapshot):
    for resource in snapshot["resources"]:
        resource.update(occupied=20, capacity=100, remaining=2)
    snapshot["resources"].append({"id": "shared", "remaining": 2, "extra_limit": 0})
    first, other = snapshot["candidates"]
    first.update(verified_class_level="E4", resources={"a": 1, "shared": 1})
    other.update(student="other", resources={"b": 1, "shared": 1})
    snapshot["candidates"].append(dict(first, id="senior-2", student="senior-2"))
    snapshot.update(department_section_grants={"a": 1, "b": 1}, department_reference="recorded plan",
                    e4_balance_allowance_pp=2)
    return snapshot


def test_e4_allowance_admits_another_e4_without_losing_course_access(senior_snapshot):
    report = solve_snapshot(senior_snapshot)
    assert report["new_course_access_count"] == 2
    assert set(report["selected_candidate_ids"]) == {"a", "senior-2"}
    assert report["e4_preference"]["strict_plan_e4_access"] == {"X": 1}
    assert report["e4_preference"]["selected_e4_access"] == {"X": 2}
    assert report["solver"]["balance"][0]["gap_change_pp"] == pytest.approx(2)


def test_e4_allowance_blocks_wider_gap_and_does_not_relax_eligibility(senior_snapshot):
    senior_snapshot["e4_balance_allowance_pp"] = 1.9
    assert solve_snapshot(senior_snapshot)["e4_preference"]["selected_e4_access"] == {"X": 1}
    senior_snapshot["e4_balance_allowance_pp"] = 2
    senior_snapshot["candidates"][-1]["allowed"] = False
    assert solve_snapshot(senior_snapshot)["e4_preference"]["selected_e4_access"] == {"X": 1}


def test_e4_allowance_requires_verified_standing_to_widen_gap(senior_snapshot):
    del senior_snapshot["candidates"][0]["verified_class_level"]
    del senior_snapshot["candidates"][-1]["verified_class_level"]
    senior_snapshot["candidates"][-1]["priority"] = 10
    report = solve_snapshot(senior_snapshot)
    assert report["e4_preference"]["selected_e4_access"] == {}
    assert report["solver"]["balance"][0]["gap_change_pp"] == pytest.approx(0)


def test_department_benchmark_no_feasible_plan_is_not_returned_as_a_shortfall(snapshot):
    snapshot.update(department_section_grants={"a": 0, "b": 1}, department_reference="recorded plan")
    snapshot["candidates"].pop()
    with pytest.raises(AllocationError, match="meets department access and balance"):
        solve_snapshot(snapshot)


def test_equal_total_access_cannot_hide_reduced_access_in_a_course(snapshot):
    second_course = deepcopy(snapshot["resources"][0])
    second_course.update(id="y", balance_group="Y")
    snapshot["resources"] += [second_course, {"id": "shared", "remaining": 1, "extra_limit": 0}]
    for option in snapshot["candidates"]:
        option["resources"]["shared"] = 1
    candidate = deepcopy(snapshot["candidates"][0])
    candidate.update(id="y", course="Y", resources={"y": 1, "shared": 1}, priority=100)
    snapshot["candidates"].append(candidate)
    snapshot.update(department_section_grants={"a": 1, "b": 0, "y": 0}, department_reference="recorded plan")
    report = solve_snapshot(snapshot)
    assert report["selected_candidate_ids"] == ["a"]
    assert {row["course"]: row["access_change"] for row in report["solver"]["balance"]} == {
        "X": 0, "Y": 0,
    }


@pytest.mark.parametrize("grants", [{"a": 1}, {"a": 0, "b": True}, None])
def test_department_baseline_must_cover_the_shared_inventory(snapshot, grants):
    snapshot.update(department_section_grants=grants, department_reference="recorded plan")
    with pytest.raises(AllocationError, match="[Dd]epartment"):
        solve_snapshot(snapshot)


def test_duplicate_submissions_cannot_inflate_distinct_course_access(snapshot):
    extra = deepcopy(snapshot["candidates"][1])
    extra["id"] = "duplicate"
    snapshot["candidates"].append(extra)
    assert solve_snapshot(snapshot)["new_course_access_count"] == 1


def test_department_reviews_only_requests_without_a_proposed_placement(snapshot):
    snapshot["resources"][0]["remaining"] = 0
    snapshot["resources"][1]["remaining"] = 1
    waiting = deepcopy(snapshot["candidates"][0])
    waiting.update(id="waiting-a", student="waiting")
    snapshot["candidates"].append(waiting)
    snapshot["request_roster"] = [
        {"student": student, "course": "X"}
        for student in ("student", "waiting", "missing", "missing")
    ]
    report = solve_snapshot(snapshot)
    assert report["selected_candidate_ids"] == ["b"]
    assert report["department_review"] == {
        "coverage": "supplied_roster",
        "requests": [
            {
                "student": student,
                "course": "X",
                "decision_action": "human_intervention",
                "status": "pending_department_review",
                "reason": reason,
            }
            for student, reason in [
                ("missing", "no_candidate_supplied"),
                ("waiting", "no_placement_proposed"),
            ]
        ],
    }


def test_review_roster_must_include_candidate_requests(snapshot):
    snapshot["request_roster"] = []
    with pytest.raises(AllocationError, match="include every candidate request"):
        solve_snapshot(snapshot)


@pytest.fixture
def mixed_snapshot(snapshot):
    snapshot["request_kind"] = "mixed_existing_sections"
    snapshot["resources"][0].update(occupied=10, remaining=0)
    snapshot["resources"][1].update(occupied=9, remaining=1)
    snapshot["resources"].append({"id": "room-b", "occupied": 9, "remaining": 1, "extra_limit": 0})
    keep, move = snapshot["candidates"]
    keep.update(not_already_enrolled=False, retains_existing=True, requested=False)
    move.update(not_already_enrolled=False, requested=True, resources={"b": 1, "room-b": 1})
    new = dict(keep, id="new-a", student="new", not_already_enrolled=True, requested=True)
    del new["retains_existing"]
    snapshot["candidates"].append(new)
    return snapshot


def test_mixed_snapshot_can_free_a_seat_without_losing_existing_access(mixed_snapshot):
    report = solve_snapshot(mixed_snapshot)
    assert set(report["selected_candidate_ids"]) == {"b", "new-a"}
    assert report["new_course_access_count"] == report["preserved_existing_access_count"] == 1
    assert report["department_review"]["requests"] == []
    assert [row["final_enrollment"] for row in report["solver"]["balance"][0]["sections"]] == [10, 10]


def test_mixed_snapshot_retains_seat_when_alternate_shared_room_is_full(mixed_snapshot):
    mixed_snapshot["resources"][-1]["remaining"] = 0
    report = solve_snapshot(mixed_snapshot)
    assert report["selected_candidate_ids"] == ["a"]
    assert report["new_course_access_count"] == 0
    assert report["preserved_existing_access_count"] == 1
    assert [row["student"] for row in report["department_review"]["requests"]] == ["new"]


def test_mixed_snapshot_requires_a_retention_option(mixed_snapshot):
    mixed_snapshot["candidates"][0]["retains_existing"] = False
    with pytest.raises(AllocationError, match="exactly one retention option"):
        solve_snapshot(mixed_snapshot)


def test_mixed_snapshot_requires_held_seat_in_starting_occupancy(mixed_snapshot):
    mixed_snapshot["resources"][0]["occupied"] = 0
    with pytest.raises(AllocationError, match="include every retained seat"):
        solve_snapshot(mixed_snapshot)


def test_mixed_benchmark_rejects_switch_that_worsens_fill_rate_gap(mixed_snapshot):
    mixed_snapshot["resources"][0].update(occupied=9, remaining=1)
    mixed_snapshot["candidates"].pop()
    mixed_snapshot.update(
        department_final_enrollments={"a": 9, "b": 9}, department_reference="recorded plan"
    )
    report = solve_snapshot(mixed_snapshot)
    assert report["selected_candidate_ids"] == ["a"]
    assert report["solver"]["balance"][0]["gap_change_pp"] == 0


def test_mixed_benchmark_preserves_department_new_course_access(mixed_snapshot):
    mixed_snapshot["resources"][1].update(occupied=8, remaining=2)
    mixed_snapshot.update(
        department_final_enrollments={"a": 10, "b": 9}, department_reference="recorded plan"
    )
    report = solve_snapshot(mixed_snapshot)
    assert set(report["selected_candidate_ids"]) == {"b", "new-a"}
    assert report["new_course_access_count"] == 1
    assert report["solver"]["balance"][0]["access_change"] == 0


def test_mixed_benchmark_can_improve_balance_for_a_transfer(mixed_snapshot):
    mixed_snapshot["resources"][1].update(occupied=8, remaining=2)
    mixed_snapshot["candidates"].pop()
    mixed_snapshot.update(
        department_final_enrollments={"a": 10, "b": 8}, department_reference="recorded plan"
    )
    report = solve_snapshot(mixed_snapshot)
    assert report["selected_candidate_ids"] == ["b"]
    assert report["solver"]["balance"][0]["gap_change_pp"] == pytest.approx(-20)


def test_mixed_benchmark_must_account_for_the_existing_holding(mixed_snapshot):
    mixed_snapshot.update(
        department_final_enrollments={"a": 9, "b": 9}, department_reference="recorded plan"
    )
    with pytest.raises(AllocationError, match="all existing holdings"):
        solve_snapshot(mixed_snapshot)


@pytest.mark.parametrize(
    "flag", ["eligibility_verified", "timetable_verified", "not_already_enrolled"]
)
@pytest.mark.parametrize("value", [None, False, "true", 1])
def test_unknown_or_unverified_candidate_facts_are_pending(snapshot, flag, value):
    snapshot["candidates"][0][flag] = value
    with pytest.raises(AllocationError, match="pending"):
        solve_snapshot(snapshot)


@pytest.mark.parametrize(
    "key,value",
    [
        ("evidence_status", "reconstructed"),
        ("evidence_status", "unknown"),
        ("complete_section_inventory", False),
        ("request_kind", "section_change"),
        ("evidence_reference", ""),
    ],
)
def test_incomplete_or_unsupported_snapshots_are_not_accepted(snapshot, key, value):
    snapshot[key] = value
    with pytest.raises(AllocationError):
        solve_snapshot(snapshot)


def test_no_silent_default_for_unknown_starting_occupancy(snapshot):
    del snapshot["resources"][0]["occupied"]
    with pytest.raises(AllocationError, match="occupancy"):
        solve_snapshot(snapshot)


def test_unknown_extra_seat_authorization_is_not_replaced_with_zero(snapshot):
    del snapshot["resources"][0]["extra_limit"]
    with pytest.raises(AllocationError, match="extra_limit"):
        solve_snapshot(snapshot)


def test_extra_seat_authorization_must_be_shared_across_course_sections(snapshot):
    for resource in snapshot["resources"]:
        resource.update(remaining=0, extra_limit=1)
    with pytest.raises(AllocationError, match="per-course"):
        solve_snapshot(snapshot)
    for resource in snapshot["resources"]:
        resource["expansion_group"] = "X"
    snapshot["expansion_limits"] = {"X": 1}
    second = deepcopy(snapshot["candidates"][1])
    second.update(id="other-student", student="other")
    snapshot["candidates"].append(second)
    assert solve_snapshot(snapshot)["new_course_access_count"] == 1


def test_an_assignment_cannot_consume_two_sections_and_count_as_one_new_course(snapshot):
    snapshot["candidates"][0]["resources"] = {"a": 1, "b": 1}
    with pytest.raises(AllocationError, match="exactly one"):
        solve_snapshot(snapshot)


def test_runs_record_hashes_and_never_overwrite_evidence(snapshot, tmp_path):
    facts = tmp_path / "facts.json"
    facts.write_text(json.dumps(snapshot))
    out = tmp_path / "run"
    run_snapshot(facts, out)
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["input_sha256_before"] == manifest["input_sha256_after"]
    assert manifest["configuration"]["balance_tolerance_pp"] == 0
    assert json.loads((out / "results.json").read_text())["input_evidence_status"] == "synthetic"
    with pytest.raises(AllocationError, match="already exists"):
        run_snapshot(facts, out)

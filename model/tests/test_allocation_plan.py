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


def test_duplicate_submissions_cannot_inflate_distinct_course_access(snapshot):
    extra = deepcopy(snapshot["candidates"][1])
    extra["id"] = "duplicate"
    snapshot["candidates"].append(extra)
    assert solve_snapshot(snapshot)["new_course_access_count"] == 1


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

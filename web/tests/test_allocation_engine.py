"""Synthetic allocation checks, including an independent exhaustive-search oracle."""

import itertools
import json
import random
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from capsis_allocation import AllocationError, Candidate, Resource, allocate
from capsis_allocation.eligibility import major_matches


def test_cardinality_then_priority_then_preference():
    resources = {"a": Resource(1), "b": Resource(1)}
    candidates = [
        Candidate("one", {"a": 1, "b": 1}, priority=1000, value=1e9),
        Candidate("two", {"a": 1}, priority=1),
        Candidate("three", {"b": 1}, priority=1),
    ]
    assert allocate(candidates, resources).chosen == (1, 2)
    # Preference cannot outweigh even a one-point difference in staff priority.
    candidates = [
        Candidate("one", {"a": 1}, priority=2),
        Candidate("two", {"a": 1}, priority=1, value=1e9),
    ]
    assert allocate(candidates, {"a": Resource(1)}).chosen == (0,)


def test_joint_allocation_beats_greedy_and_checks_conflicts():
    candidates = [
        Candidate("a", {"one": 1}, value=10),
        Candidate("a", {"two": 1}),
        Candidate("b", {"one": 1}),
    ]
    resources = {"one": Resource(1), "two": Resource(1)}
    assert allocate(candidates, resources).chosen == (1, 2)
    result = allocate(candidates, resources, conflicts=[(1, 2)])
    assert len(result.chosen) == 1


def test_projected_balance_uses_occupancy_rates():
    resources = {
        "large": Resource(5, balance_group="course", occupied=80, capacity=100),
        "small": Resource(5, balance_group="course", occupied=10, capacity=20),
    }
    result = allocate([Candidate("a", {"large": 1}), Candidate("a", {"small": 1})], resources)
    assert result.chosen == (1,)
    assert "balance" in result.completed_objectives


def test_balance_can_precede_requested_section_preference():
    resources = {
        "fuller": Resource(2, balance_group="course", occupied=8, capacity=10),
        "quieter": Resource(8, balance_group="course", occupied=2, capacity=10),
    }
    candidates = [Candidate("student", {"fuller": 1}, value=1000000),
                  Candidate("student", {"quieter": 1})]
    assert allocate(candidates, resources).chosen == (0,)
    result = allocate(candidates, resources, balance_before_score=True)
    assert result.chosen == (1,)
    objectives = result.completed_objectives
    assert objectives.index("balance_spread") < objectives.index("score")


def test_balance_never_sacrifices_access_or_breaks_preference_ties():
    resources = {name: Resource(1, balance_group="course", occupied=0, capacity=1)
                 for name in ("one", "two")}
    candidates = [Candidate("a", {"one": 1}, value=10), Candidate("a", {"two": 1}),
                  Candidate("b", {"one": 1})]
    assert allocate(candidates, resources, balance_before_score=True).chosen == (1, 2)
    tied = allocate(candidates[:2], resources, balance_before_score=True)
    assert tied.chosen == (0,)


def test_expansion_budgets_and_shared_resources_are_hard():
    resources = {
        "a": Resource(0, extra_limit=3, expansion_group="course"),
        "b": Resource(0, extra_limit=3, expansion_group="course"),
        "shared": Resource(1),
    }
    candidates = [Candidate("a", {"a": 1, "shared": 1}), Candidate("b", {"b": 1, "shared": 1})]
    result = allocate(candidates, resources, expansion_limits={"course": 1})
    assert len(result.chosen) == sum(result.additions.values()) == 1


def test_forbidden_candidates_cannot_be_rescued_by_high_scores():
    result = allocate(
        [Candidate("a", {"s": 1}, value=1e9, allowed=False), Candidate("b", {"s": 1})],
        {"s": Resource(1)},
    )
    assert result.chosen == (1,)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1, None])
def test_invalid_resource_data_is_rejected(value):
    with pytest.raises(AllocationError):
        allocate([Candidate("a", {"s": 1})], {"s": Resource(value)})


def test_no_unchecked_rounding_or_capacity_violation():
    for vector in ([0.5], [1.0]):
        with patch(
            "capsis_allocation.engine.milp",
            return_value=SimpleNamespace(x=np.array(vector), success=False, message="time limit"),
        ):
            with pytest.raises(AllocationError):
                allocate([Candidate("a", {"s": 1})], {"s": Resource(0)})


def test_timeout_returns_only_a_valid_incumbent_without_claiming_optimality():
    with patch(
        "capsis_allocation.engine.milp",
        return_value=SimpleNamespace(x=np.array([1.0]), success=False, message="time limit"),
    ):
        result = allocate([Candidate("a", {"s": 1})], {"s": Resource(1)})
    assert result.chosen == (0,)
    assert not result.optimal
    assert result.completed_objectives == ()


def test_small_instances_match_exhaustive_search():
    rng = random.Random(491)
    for _ in range(12):
        resources = {key: Resource(rng.randint(0, 2)) for key in ("x", "y", "shared")}
        candidates = [
            Candidate(
                i // 2,
                {rng.choice(["x", "y"]): 1, "shared": 1},
                priority=rng.randint(0, 3),
                value=rng.randint(0, 4),
            )
            for i in range(6)
        ]
        result = allocate(candidates, resources)

        def objective(indices, candidates=candidates):
            return (
                len(indices),
                sum(candidates[i].priority for i in indices),
                sum(candidates[i].value for i in indices),
            )

        feasible = []
        for bits in itertools.product((0, 1), repeat=len(candidates)):
            indices = [i for i, bit in enumerate(bits) if bit]
            if len({candidates[i].request for i in indices}) != len(indices):
                continue
            if any(
                sum(candidates[i].resources.get(k, 0) for i in indices) > r.remaining
                for k, r in resources.items()
            ):
                continue
            feasible.append(objective(indices))
        assert objective(result.chosen) == max(feasible)
        assert result.optimal


def test_major_aliases_do_not_confuse_cse_with_cce():
    assert major_matches("CSE", ["CSE"])
    assert not major_matches("CSE", ["CCE", "ECE"])
    assert major_matches("ECMP", ["CCE"])
    assert major_matches(None, ["CSE"]) is None
    assert major_matches("CSE", [])


def test_major_restrictions_are_enforced_inside_the_shared_allocator():
    forbidden = Candidate("a", {"s": 1}, value=1e9, major="CSE", allowed_majors=("CCE",))
    allowed = Candidate("b", {"s": 1}, major="CSE", allowed_majors=("CSE",))
    assert allocate([forbidden, allowed], {"s": Resource(1)}).chosen == (1,)


def test_zero_cost_expansion_reports_only_the_seats_actually_needed():
    result = allocate([Candidate("a", {"s": 1})], {"s": Resource(0, extra_limit=100)})
    assert result.additions == {"s": 1}


def test_fixed_full_section_does_not_mask_remaining_section_imbalance():
    resources = {
        "full": Resource(0, balance_group="course", occupied=10, capacity=10),
        "crowded": Resource(2, balance_group="course", occupied=8, capacity=10),
        "quieter": Resource(8, balance_group="course", occupied=2, capacity=10),
    }
    candidates = [Candidate("a", {"crowded": 1}), Candidate("a", {"quieter": 1})]
    result = allocate(candidates, resources)
    assert result.chosen == (1,)
    assert "balance_spread" in result.completed_objectives


@pytest.mark.parametrize("flag", ["False", "True", 1, None])
def test_exception_flags_cannot_be_truthy_strings_or_numbers(flag):
    candidate = Candidate("a", major="CSE", allowed_majors=("CCE",), major_exception_approved=flag)
    with pytest.raises(AllocationError, match="booleans"):
        allocate([candidate], {})


def test_timeout_diagnostics_distinguish_optimal_placements_from_unfinished_priority():
    first = SimpleNamespace(x=np.array([1.0, 0.0]), success=True)
    second = SimpleNamespace(x=None, success=False, status=1, message="time limit")
    with patch("capsis_allocation.engine.milp", side_effect=[first, second]):
        result = allocate(
            [Candidate("a", {"s": 1}), Candidate("b", {"s": 1}, priority=5)], {"s": Resource(1)}
        )
    assert result.chosen == (0,)
    assert result.placement_upper_bound == 1
    assert result.completed_objectives == ("placements",)
    assert result.stopped_at == "priority"
    assert "priority unfinished" in result.status
    assert not result.optimal
    json.dumps(result.diagnostics)


def test_balanced_small_cases_match_exhaustive_search_including_fixed_full_section():
    rng = random.Random(1126)
    for _ in range(8):
        resources = {
            "fixed": Resource(0, balance_group="x", occupied=10, capacity=10),
            "a": Resource(2, balance_group="x", occupied=rng.randint(0, 8), capacity=10),
            "b": Resource(2, balance_group="x", occupied=rng.randint(0, 8), capacity=10),
        }
        candidates = [Candidate(i // 2, {key: 1}) for i, key in enumerate(["a", "b"] * 2)]

        def objective(indices, resources=resources, candidates=candidates):
            loads = {k: sum(candidates[i].resources.get(k, 0) for i in indices) for k in resources}
            rates = [(r.occupied + loads[k]) / r.capacity for k, r in resources.items()]
            spread = sum(
                ((r.occupied + loads[k]) ** 2 - r.occupied**2) / r.capacity**2
                for k, r in resources.items()
            )
            return len(indices), -max(rates), -round(spread, 9)

        feasible = []
        for bits in itertools.product((0, 1), repeat=4):
            indices = [i for i, bit in enumerate(bits) if bit]
            if len({candidates[i].request for i in indices}) != len(indices):
                continue
            feasible.append(objective(indices))
        result = allocate(candidates, resources)
        assert objective(result.chosen) == max(feasible)

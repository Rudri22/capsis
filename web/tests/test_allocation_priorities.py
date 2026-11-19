"""Research-policy regressions; all students and capacities here are synthetic."""

import itertools
import random
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from capsis_allocation import AllocationError, Candidate, Resource, allocate
from capsis_allocation.engine import milp


def research(candidates, resources, **kwargs):
    return allocate(candidates, resources, objective_policy="course_access", **kwargs)


def two_sections():
    return {s: Resource(20, balance_group="X", occupied=20, capacity=40) for s in "ab"}


def test_scores_and_requested_sections_cannot_undo_balance():
    candidates = [
        Candidate(i, {s: 1}, value=1000 if s == "a" else -1000, requested=s == "a")
        for i in range(10)
        for s in "ab"
    ]
    result = research(candidates, two_sections())
    assert len(result.chosen) == 10
    assert sum(i % 2 == 0 for i in result.chosen) == 5
    legacy = allocate(candidates, two_sections())
    assert sum(i % 2 == 0 for i in legacy.chosen) == 10
    assert result.balance[0]["final_gap_pp"] == pytest.approx(0)
    assert result.balance[0]["reference_gap_pp"] == pytest.approx(0)
    assert result.completed_objectives.index("requested") < result.completed_objectives.index(
        "score"
    )


def test_access_precedes_priority_balance_preference_and_score():
    candidates = [
        Candidate("one", {"a": 1, "b": 1}, priority=1000, value=1e9, requested=True),
        Candidate("two", {"a": 1}, value=-1e6),
        Candidate("three", {"b": 1}, value=-1e6),
    ]
    assert research(candidates, {"a": Resource(1), "b": Resource(1)}).chosen == (1, 2)


def test_recorded_priority_precedes_balance():
    resources = {
        "a": Resource(1, balance_group="X", occupied=9, capacity=10),
        "b": Resource(9, balance_group="X", occupied=1, capacity=10),
        "shared": Resource(1),
    }
    candidates = [
        Candidate("priority", {"a": 1, "shared": 1}, priority=1),
        Candidate("other", {"b": 1, "shared": 1}, value=1e9, requested=True),
    ]
    assert research(candidates, resources).chosen == (0,)


def test_unequal_sizes_use_fixed_fill_rates_and_include_no_candidate_sections():
    resources = {
        "large": Resource(20, balance_group="X", occupied=80, capacity=100),
        "small": Resource(10, balance_group="X", occupied=10, capacity=20),
        "fixed": Resource(0, balance_group="X", occupied=7, capacity=10),
    }
    result = research(
        [
            Candidate("one", {"large": 1}, value=1e9, requested=True),
            Candidate("one", {"small": 1}),
        ],
        resources,
    )
    assert result.chosen == (1,)
    assert len(result.balance[0]["sections"]) == 3
    assert result.balance[0]["final_gap_pp"] == pytest.approx(25)


def test_fixed_full_section_cannot_mask_poorer_dispersion():
    resources = {
        "full": Resource(0, balance_group="X", occupied=10, capacity=10),
        "crowded": Resource(2, balance_group="X", occupied=8, capacity=10),
        "quiet": Resource(8, balance_group="X", occupied=2, capacity=10),
        "empty": Resource(0, balance_group="X", occupied=0, capacity=10),
    }
    result = research(
        [
            Candidate("one", {"crowded": 1}, value=1e9, requested=True),
            Candidate("one", {"quiet": 1}),
        ],
        resources,
    )
    assert result.chosen == (1,)
    assert result.balance[0]["final_gap_pp"] == pytest.approx(100)


def test_requested_section_precedes_disruption_and_learned_score_after_balance():
    resources = {s: Resource(1) for s in "ab"}
    result = research(
        [
            Candidate("one", {"a": 1}, value=-1000, requested=True, disruption=10),
            Candidate("one", {"b": 1}, value=1000),
        ],
        resources,
    )
    assert result.chosen == (0,)


def test_disruption_and_expansion_cost_precede_learned_score():
    result = research(
        [
            Candidate("one", {"a": 1}, value=1000, disruption=1),
            Candidate("one", {"b": 1}, value=-1000),
        ],
        {"a": Resource(1), "b": Resource(1)},
    )
    assert result.chosen == (1,)


def test_expansion_cost_precedes_learned_score():
    result = research(
        [
            Candidate("one", {"a": 1}, value=1000),
            Candidate("one", {"b": 1}, value=-1000),
        ],
        {"a": Resource(0, extra_limit=1, extra_cost=1), "b": Resource(1)},
    )
    assert result.chosen == (1,)


def test_research_policy_preserves_major_shared_room_and_integer_course_budget_constraints():
    resources = {
        "a": Resource(0, extra_limit=2, expansion_group="X"),
        "b": Resource(0, extra_limit=2, expansion_group="X"),
        "room": Resource(1.5),
    }
    candidates = [
        Candidate(
            "forbidden", {"a": 1, "room": 1}, major="CSE", allowed_majors=("CCE",), value=1e9
        ),
        Candidate("one", {"a": 1, "room": 1}),
        Candidate("two", {"b": 1, "room": 1}),
    ]
    result = research(candidates, resources, expansion_limits={"X": 2})
    assert len(result.chosen) == sum(result.additions.values()) == 1
    assert 0 not in result.chosen


def test_new_section_cannot_open_only_to_improve_balance():
    resources = {
        "a": Resource(1, balance_group="X", occupied=9, capacity=10),
        "b": Resource(9, balance_group="X", occupied=1, capacity=10),
        "opening": Resource(0, extra_limit=1, opening=True),
    }
    result = research(
        [
            Candidate("one", {"a": 1}),
            Candidate("one", {"b": 1, "opening": 1}, value=1000, requested=True),
        ],
        resources,
    )
    assert result.chosen == (0,)
    assert result.additions == {}
    assert result.completed_objectives.index("openings") < result.completed_objectives.index(
        "balance_gap"
    )
    # An authorized opening remains possible when it is needed for greater access.
    assert research([Candidate("one", {"opening": 1})], resources).additions == {"opening": 1}


def test_each_course_keeps_one_jointly_feasible_balance_reference():
    resources = {
        (c, s): Resource(4, balance_group=c, occupied=0, capacity=4) for c in "XY" for s in "ab"
    }
    # Shared demand couples the courses: the two independent zero-gap minima
    # cannot coexist. Either course may win the tie, but preferences cannot later
    # exchange one course's worse gap for the other's improvement.
    candidates = [
        Candidate("one", {("X", "a"): 1, ("Y", "a"): 2}),
        Candidate("one", {("X", "a"): 2, ("Y", "a"): 1}, requested=True, value=1e9),
    ]
    result = research(candidates, resources)
    refs = [c["reference_gap_pp"] for c in result.balance]
    assert sorted(refs) == [25, 50]
    for course in result.balance:
        assert course["final_gap_pp"] <= course["reference_gap_pp"] + 1e-5


def test_nonzero_tolerance_is_explicit_and_reported_in_percentage_points():
    candidates = [Candidate("one", {"a": 1}, requested=True), Candidate("one", {"b": 1})]
    resources = {
        "a": Resource(5, balance_group="X", occupied=5, capacity=10),
        "b": Resource(6, balance_group="X", occupied=4, capacity=10),
    }
    assert research(candidates, resources).chosen == (1,)
    tolerant = research(candidates, resources, balance_tolerance_pp=20)
    assert tolerant.chosen == (0,)
    assert tolerant.balance[0]["reference_gap_pp"] == pytest.approx(0)
    assert tolerant.balance[0]["final_gap_pp"] == pytest.approx(20)
    assert tolerant.diagnostics["balance_tolerance_pp"] == 20


def test_single_section_balance_is_not_applicable_and_empty_inputs_still_report_inventory():
    resources = {"only": Resource(1, balance_group="X", occupied=2, capacity=10)}
    for candidates in ([], [Candidate("one", {"only": 1})]):
        result = research(candidates, resources)
        assert result.balance[0]["final_gap_pp"] is None
        assert result.balance[0]["reference_gap_pp"] is None


def test_research_timeout_keeps_access_incumbent_without_claiming_balanced_optimum():
    calls = 0

    def stop_after_access(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return milp(*args, **kwargs)
        return SimpleNamespace(x=None, success=False, status=1, message="time limit", mip_gap=0.5)

    with patch("capsis_allocation.engine.milp", side_effect=stop_after_access):
        result = research([Candidate("one", {"a": 1}), Candidate("one", {"b": 1})], two_sections())
    assert len(result.chosen) == 1
    assert not result.optimal
    assert result.completed_objectives == ("placements",)
    assert result.stopped_at == "balance_gap"
    assert result.balance[0]["reference_gap_pp"] is None
    assert result.diagnostics["stage_results"]["balance_gap"]["relative_gap"] == 0.5


@pytest.mark.parametrize("capacity", [None, 0, -1, float("nan")])
def test_unknown_or_invalid_balance_targets_are_rejected_even_with_no_candidates(capacity):
    with pytest.raises(AllocationError, match="capacity"):
        research([], {"s": Resource(1, balance_group="X", capacity=capacity)})


@pytest.mark.parametrize("tolerance", [-1, float("nan"), True, 101])
def test_invalid_tolerance_is_rejected(tolerance):
    with pytest.raises(AllocationError, match="tolerance"):
        research([], {}, balance_tolerance_pp=tolerance)


def test_small_research_instances_match_independent_enumeration():
    rng = random.Random(49119)
    for _ in range(10):
        resources = {
            s: Resource(2, balance_group="X", occupied=rng.randint(0, 3), capacity=5) for s in "ab"
        }
        candidates = [
            Candidate(i // 2, {s: 1}, priority=i // 2, value=rng.randint(-5, 5), requested=s == "a")
            for i, s in enumerate("ab" * 3)
        ]

        def objective(indices, candidates=candidates, resources=resources):
            loads = {s: sum(candidates[i].resources.get(s, 0) for i in indices) for s in resources}
            fills = [(r.occupied + loads[s]) / r.capacity for s, r in resources.items()]
            return (
                len(indices),
                sum(candidates[i].priority for i in indices),
                -round(max(fills) - min(fills), 8),
                -round(sum(x * x for x in fills), 8),
                sum(candidates[i].requested for i in indices),
                sum(candidates[i].value for i in indices),
            )

        feasible = []
        for bits in itertools.product((0, 1), repeat=len(candidates)):
            indices = [i for i, bit in enumerate(bits) if bit]
            if len({candidates[i].request for i in indices}) != len(indices):
                continue
            if any(
                sum(candidates[i].resources.get(s, 0) for i in indices) > r.remaining
                for s, r in resources.items()
            ):
                continue
            feasible.append(objective(indices))
        result = research(candidates, resources)
        assert result.optimal
        assert objective(result.chosen) == max(feasible)

"""Research adapters must use exactly the website's engine and preserve hard limits."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from capsis_model.allocation import AllocationError, allocate
from capsis_model.optimizer import OptimizerConfig, greedy, solve


def test_model_and_web_import_identical_allocator():
    from capsis_allocation import allocate as website_allocate

    assert allocate is website_allocate


def test_research_honors_known_physical_ceiling():
    frame = pd.DataFrame(
        {
            "request_id": ["a", "b"],
            "option_id": ["101", "101"],
            "course": ["X", "X"],
            "clash_minutes": [0, 0],
        }
    )
    sections = pd.DataFrame(
        {"crn": [101], "course": ["X"], "capacity": [40], "room_capacity": [40]}
    )
    result = solve(
        frame,
        np.array([0.9, 0.8]),
        pd.Series({101: 0}),
        OptimizerConfig(max_added_seats=8),
        sections=sections,
    )
    assert result.chosen.sum() == 0


def test_legacy_greedy_name_cannot_bypass_global_new_section_budget():
    frame = pd.DataFrame(
        {
            "request_id": ["a", "b"],
            "option_id": ["NEW", "NEW"],
            "course": ["X", "Y"],
            "clash_minutes": [0, 0],
        }
    )
    result = greedy(
        frame, np.array([0.9, 0.8]), pd.Series(dtype=float), OptimizerConfig(max_new_sections=1)
    )
    assert result.chosen.sum() == 1


def test_research_checks_two_requests_in_same_students_week():
    frame = pd.DataFrame(
        {
            "request_id": ["a", "b"],
            "student": ["s", "s"],
            "option_id": ["101", "102"],
            "course": ["X", "Y"],
            "clash_minutes": [0, 0],
            "days": ["M", "M"],
            "start_minute": [600, 610],
            "end_minute": [650, 660],
        }
    )
    result = solve(
        frame,
        np.array([0.9, 0.8]),
        pd.Series({101: 1, 102: 1}),
        replace(OptimizerConfig(), max_added_seats=0),
    )
    assert result.chosen.sum() == 1


@pytest.mark.parametrize("crn", ["not-a-crn", "", "101.5", "-1"])
def test_invalid_crn_cannot_become_a_placement_without_resource_consumption(crn):
    frame = pd.DataFrame(
        {"request_id": ["a"], "option_id": [crn], "course": ["X"], "clash_minutes": [0]}
    )
    with pytest.raises(AllocationError, match="CRN"):
        solve(frame, np.array([0.99]), pd.Series(dtype=float))


def test_physical_ceiling_limits_public_free_seats_as_well_as_expansion():
    frame = pd.DataFrame(
        {
            "request_id": list("abcdef"),
            "option_id": ["101"] * 6,
            "course": ["X"] * 6,
            "clash_minutes": [0] * 6,
        }
    )
    sections = pd.DataFrame(
        {"crn": [101], "course": ["X"], "capacity": [50], "room_capacity": [40]}
    )
    # 50 public seats minus 15 free = 35 enrolled. A 40-seat room permits only 5.
    result = solve(
        frame,
        np.full(6, 0.9),
        pd.Series({101: 15}),
        OptimizerConfig(max_added_seats=8),
        sections=sections,
    )
    assert result.chosen.sum() == 5
    assert result.attrs["added"] == {}


def test_duplicate_course_is_blocked_even_without_meeting_columns():
    frame = pd.DataFrame(
        {
            "request_id": ["a", "b"],
            "student": ["s", "s"],
            "option_id": ["101", "102"],
            "course": ["X", "X"],
            "clash_minutes": [0, 0],
        }
    )
    result = solve(
        frame, np.array([0.9, 0.8]), pd.Series({101: 1, 102: 1}), OptimizerConfig(max_added_seats=0)
    )
    assert result.chosen.sum() == 1

"""Shared room limits use complete meetings and whole students; synthetic data only."""
import numpy as np
import pandas as pd
import pytest

from capsis_model.department import _seats, joint_room_left


@pytest.mark.parametrize(("sections", "left", "expected"), [
    ({1: ["a"], 2: ["b"]}, {"a": 3, "b": 4}, 7),
    ({1: ["a"], 2: ["a"]}, {"a": 10}, 10),
    ({1: ["a", "b"], 2: ["a", "c"]}, {"a": 10, "b": 3, "c": 2}, 5),
    ({1: ["a", "a"]}, {"a": 3}, 3),
    ({1: ["a"]}, {"a": -2}, 0),
    # Two disconnected odd cycles: rounding the combined LP bound (3) still fails.
    ({1: ["a", "c"], 2: ["a", "b"], 3: ["b", "c"],
      4: ["d", "f"], 5: ["d", "e"], 6: ["e", "f"]},
     dict.fromkeys("abcdef", 1), 2),
])
def test_joint_room_allocation_respects_every_resource(sections, left, expected):
    assert joint_room_left(sections, left) == expected


@pytest.mark.parametrize(("sections", "left"), [
    ({}, {}),
    ({1: []}, {}),
    ({1: ["a"], 2: []}, {"a": 10}),
    ({1: ["a"]}, {}),
    ({1: ["a"]}, {"a": np.nan}),
    ({1: ["a"]}, {"a": np.inf}),
])
def test_incomplete_resource_limits_stay_unknown(sections, left):
    assert np.isnan(joint_room_left(sections, left))


def room_features(meetings, crns=(101,)):
    t = 202610
    f = pd.DataFrame([dict(request_id="r", term_code=t, student="demo",
                           option_id=str(c), capacity=40) for c in crns])
    requests = pd.DataFrame([dict(request_id="r", term_code=t,
                                  start_time="2025-05-01 09:00",
                                  completion_time="2025-05-01 09:05")])
    dept = {
        "enrollments": pd.DataFrame(columns=["term_code", "student", "crn"]),
        "overrides": pd.DataFrame(columns=["term_code", "student", "crn",
                                           "override_code", "activity_date"]),
        "resis_sections": pd.DataFrame([
            dict(term_code=t, crn=c, enrolled=0, public_limit=40) for c in crns]),
        "resis_meetings": pd.DataFrame(meetings).assign(term_code=t),
    }
    decisions = pd.DataFrame(columns=["term_code", "student", "outcome", "placed_crn"])
    return _seats(f, dept, decisions, requests)


def meeting(crn=101, **changes):
    return dict(dict(crn=crn, group_crns=str(crn), room="R1", room_capacity=60,
                     group_enrolled=0, days="M", start_24="09:00", end_24="10:00"),
                **changes)


@pytest.mark.parametrize("missing", ["room_capacity", "group_enrolled"])
@pytest.mark.parametrize("reverse", [False, True])
def test_unknown_mandatory_meeting_invalidates_section_and_course(missing, reverse):
    meetings = [meeting(), meeting(room="LAB", days="T", **{missing: np.nan})]
    result = room_features(meetings[::-1] if reverse else meetings)
    assert result["room_seats_left_at_open"].isna().all()
    assert result["course_room_left"].isna().all()


def test_one_known_section_does_not_hide_another_sections_missing_meeting():
    result = room_features([meeting(), meeting(102, room="R2"),
                            meeting(102, room="LAB", room_capacity=np.nan)], (101, 102))
    assert result["room_seats_left_at_open"].iloc[0] == 60
    assert np.isnan(result["room_seats_left_at_open"].iloc[1])
    assert result["course_room_left"].isna().all()


def test_section_with_no_meetings_makes_course_total_unknown():
    result = room_features([meeting()], (101, 102))
    assert result["course_room_left"].isna().all()


def test_known_lecture_and_lab_use_the_tighter_limit():
    result = room_features([meeting(), meeting(room="LAB", days="T", room_capacity=8)])
    assert result["room_seats_left_at_open"].iloc[0] == 8
    assert result["course_room_left"].iloc[0] == 8


@pytest.mark.parametrize(("second_day", "expected"), [("M", 10), ("T", 20)])
def test_same_room_shares_only_at_the_same_meeting_time(second_day, expected):
    result = room_features([
        meeting(room_capacity=10, group_crns="101 102"),
        meeting(102, room_capacity=10, group_crns="101 102", days=second_day),
    ], (101, 102))
    assert result["course_room_left"].eq(expected).all()


def test_unknown_course_capacity_does_not_fall_back_to_known_section_counts():
    from capsis_model.trees import request_table

    rows = pd.DataFrame([
        dict(request_id="r", term_code=202610, student="demo", outcome="placed_requested",
             option_id=str(c), is_new_section_option=False, is_requested_section=(c == 101),
             room_seats_left_at_open=60, course_room_left=np.nan,
             course_seats_published=80, course_total_requests_per_seat=15 / 80)
        for c in (101, 102)
    ])
    decisions = pd.DataFrame([dict(request_id="r", section_from=None, label_source=None)])
    assert np.isnan(request_table(rows, decisions).loc["r", "course_unmet_room"])

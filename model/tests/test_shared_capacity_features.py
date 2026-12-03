import numpy as np
import pandas as pd
import pytest

from capsis_model.shared_capacity_features import build_inventory, maximum_places, rebuild


def sources(enrolled=8):
    sections = pd.DataFrame([
        {"term_code": "202710", "crn": "10001", "course": "EECE 490",
         "public_limit": 25, "enrolled": 25},
        {"term_code": "202710", "crn": "10002", "course": "EECE 690",
         "public_limit": 10, "enrolled": enrolled},
    ])
    meetings = pd.DataFrame([
        {"term_code": "202710", "crn": crn, "room": "A 101", "days": "MWF",
         "start_24": "09:00", "end_24": "09:50", "room_capacity": 40,
         "room_capacity_status": "confirmed", "sharing_group_id": "pair", "meeting_type": "Lecture"}
        for crn in ["10001", "10002"]
    ])
    return sections, meetings


@pytest.mark.parametrize("enrolled,expected", [(10, 5), (8, 7), (12, 5)])
def test_shared_simulation_counts_unfilled_places_once(enrolled, expected):
    sections, meetings = sources(enrolled)
    facts, resources = build_inventory(sections, meetings)
    assert {fact["available"] for fact in facts.values()} == {expected}
    assert maximum_places(facts, facts, resources) == expected


def test_live_public_limits_are_not_substituted_for_underfilled_occupancy():
    sections, meetings = sources(8)
    sections.loc[0, "enrolled"] = 23
    facts, resources = build_inventory(sections, meetings)
    assert maximum_places(facts, facts, resources) == 9


def test_other_time_in_same_room_is_not_a_shared_seat_constraint():
    sections, meetings = sources()
    meetings.loc[1, ["start_24", "end_24", "sharing_group_id"]] = ["10:00", "10:50", ""]
    facts, resources = build_inventory(sections, meetings)
    assert facts["202710", "10001"]["available"] == 15
    assert facts["202710", "10002"]["available"] == 32
    assert maximum_places(facts, facts, resources) == 47


def test_tightest_lab_and_non_requesting_users_are_retained():
    sections, meetings = sources()
    meetings.loc[len(meetings)] = {
        **meetings.iloc[1].to_dict(), "room": "Lab", "days": "T",
        "room_capacity": 9, "sharing_group_id": "",
    }
    facts, resources = build_inventory(sections, meetings)
    assert facts["202710", "10002"]["available"] == 1
    assert maximum_places([("202710", "10002")], facts, resources) == 1
    assert maximum_places([("202710", "10001")], facts, resources) == 7


@pytest.mark.parametrize("column,value", [("room_capacity", np.nan),
                                         ("room_capacity_status", "uncertain"),
                                         ("start_24", "")])
def test_an_uncertain_sharing_user_cannot_be_silently_ignored(column, value):
    sections, meetings = sources()
    meetings[column] = meetings[column].astype(object)
    meetings.loc[1, column] = value
    facts, resources = build_inventory(sections, meetings)
    assert maximum_places(facts, facts, resources) is None
    assert facts["202710", "10001"]["available"] is None


def test_feature_rebuild_uses_combined_demand_without_reading_department_labels():
    sections, meetings = sources()
    table = pd.DataFrame([
        {"term_code": "202710", "course": "EECE 490", "decision": "requested section",
         "class_level": 3, "course_unmet_room": 99, "asked_room_seats_left_at_open": 99,
         "course_total_requests_per_seat": 99},
    ], index=["r1"])
    requests = pd.DataFrame([{"term_code": "202710", "course": "EECE 490"},
                             {"term_code": "202710", "course": "EECE 690"}])
    candidates = pd.DataFrame([{"term_code": "202710", "option_id": "10001"},
                               {"term_code": "202710", "option_id": "10002"}])
    evidence = pd.DataFrame({"requested_crns": ["10001"]}, index=["r1"])
    first, _, _ = rebuild(table, requests, candidates, evidence, sections, meetings)
    table.loc["r1", "decision"] = "rejected"
    second, _, _ = rebuild(table, requests, candidates, evidence, sections, meetings)
    pd.testing.assert_frame_equal(first.drop(columns="decision"), second.drop(columns="decision"))
    assert first.loc["r1", "course_unmet_room"] == -5  # Two requests, seven shared places.
    assert first.loc["r1", "course_total_requests_per_seat"] == 2 / 35
    assert first.loc["r1", "asked_room_seats_left_at_open"] == 7
    assert second.loc["r1", "decision"] == "rejected"

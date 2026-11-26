"""Request-time schedule inputs, on small fabricated tables (no student data)."""
import numpy as np
import pandas as pd
import pytest

from capsis_model.data import Tables, option_ids
from capsis_model.evaluate import make_frame, scorers
from capsis_model.schedules import (
    PROVENANCE,
    SCHEDULE_FEATURES,
    load_schedule_meetings,
    load_schedules,
    request_time_clashes,
    schedule_features,
)


def options():
    return pd.DataFrame(dict(
        term_code=[1, 1, 1, 1], student=["a", "a", "b", "b"], request_id=["r1", "r1", "r2", "r2"],
        course="EECE 310", option_id=["10", "NEW", "10", "NEW"], is_requested_section=[1, 0, 1, 0],
        label=[1, 0, 0, 1],
    ))


def copies(provenance=PROVENANCE):
    return pd.DataFrame(dict(term_code=["1", "1", "1"], student=["a", "c", "a"], crn=["10", "10", "77"],
                             schedule_provenance=provenance))


def test_schedule_columns_count_registered_requesters_and_keep_unknown_students_unknown():
    f = schedule_features(options(), copies())
    # a and c sit in section 10, the two students with a known schedule: for a, the other one
    # (c) is 50 per 100; for b, both are 100 per 100
    assert f["section_registered_requesters"].tolist()[0] == 50
    assert f["section_registered_requesters"].tolist()[2] == 100
    assert np.isnan(f["section_registered_requesters"].iloc[1])  # a new section has no one yet
    assert f["student_registered_sections"].tolist()[:2] == [2, 2]
    assert f["student_registered_sections"].iloc[2:].isna().all()  # b has no known schedule


def test_the_students_count_leaves_out_the_requested_course_and_its_twin():
    sched = pd.DataFrame(dict(term_code="1", student="a", crn=["10", "11", "77", "88"],
                              course=["EECE 310", "EECE 610", "PHYS 210", "MATH 201"],
                              schedule_provenance=PROVENANCE))
    req = pd.DataFrame(dict(request_id=["r1", "r2"], cross_listed_as=["EECE 610", None]))
    f = schedule_features(options(), sched, req)
    assert f["student_registered_sections"].tolist()[:2] == [2, 2]  # EECE 310 and its twin left out
    assert f["student_registered_sections"].iloc[2:].isna().all()  # b: no schedule, still unknown


def test_a_known_but_empty_request_time_schedule_counts_zero_not_unknown():
    f = schedule_features(options(), copies(), known_students={("r1", "1", "a"), ("r2", "1", "b")})
    assert f["student_registered_sections"].iloc[2:].tolist() == [0.0, 0.0]  # b: all granted
    assert schedule_features(options(), copies())["student_registered_sections"].iloc[2:].isna().all()


def test_only_the_request_time_copies_are_loaded(tmp_path):
    copies().to_csv(tmp_path / "schedules_without_granted_sections.csv", index=False)
    assert len(load_schedules(tmp_path)) == 3
    copies().drop(columns="schedule_provenance").to_csv(
        tmp_path / "schedules_without_granted_sections.csv", index=False)
    with pytest.raises(ValueError, match="request-time schedule copies"):
        load_schedules(tmp_path)


def test_schedule_inputs_reach_gb_graph_only():
    sc = {s.name: s for s in scorers(feature_set="transfer", catalogue_features=True,
                                     schedules=copies())}
    assert set(SCHEDULE_FEATURES) <= set(sc["gb_graph"].features)
    assert not set(SCHEDULE_FEATURES) & set(sc["gb_no_graph"].features)
    assert [s.name for s in scorers()] == ["rule_baseline", "gb_no_graph", "gb_graph"]  # default unchanged


# A later-granted section must not reach the clash inputs (review on PR #46). Student S1 asks for
# EECE 300 section 101 (MW 10:00) and, at request time, sits in EECE 300 section 102 (TR 10:00),
# PHYS 210 (F) and HIST 201 (TR 10:50). Staff later
# granted EECE 400 section 401 (MW 10:25), so the pipeline's final-schedule clash says section 101
# clashes for 50 minutes. At request time 101 is clash-free and 102 clashes with HIST 201 only (the
# requested course itself is left out). S2 has no copied schedule, so their clashes are unknown.
def clash_tables():
    base = {
        "term_code": 202520, "term_type": "spring", "major": "CCE", "error_type": "capacity",
        "course": "EECE 300", "days": "MW", "has_petition": False, "is_lab": False,
        "is_cross_listed": False, "has_student_note": False, "note_time_conflict": False,
        "note_graduating": False, "note_focus_area": False, "class_level": 3, "course_level": 300,
        "hours_since_form_open": 1.0, "requests_this_term": 1, "section": 1, "start_minute": 600,
        "duration": 75, "capacity": 20, "room_capacity": 25, "room_slack": 5, "sections_of_course": 2,
        "earlier_requests_for_section": 0, "demand_pressure": 1.0,
    }
    rows = []
    for rid, student, final_clash in (("r1", "S1", {101: 50, 102: 0}), ("r2", "S2", {101: 0, 102: 0})):
        for crn, new in ((101, False), (102, False), (None, True)):
            rows.append(dict(base, request_id=rid, student=student, candidate_crn=crn,
                             is_new_section_option=new, is_requested_section=crn == 101,
                             clash_minutes=None if new else final_clash[crn],
                             label=1 if crn == 101 else 0))
    opts = pd.DataFrame(rows)
    opts["option_id"] = option_ids(opts)
    dec = pd.DataFrame({"request_id": ["r1", "r2"], "term_code": 202520, "train_default": True,
                        "outcome": "placed_requested"})
    req = pd.DataFrame({"request_id": ["r1", "r2"], "term_code": 202520, "student": ["S1", "S2"],
                        "course": "EECE 300", "cross_listed_as": None, "hours_since_form_open": [1.0, 2.0]})
    sched = pd.DataFrame({"term_code": "202520", "student": "S1", "crn": ["102", "900", "950"],
                          "schedule_provenance": PROVENANCE})
    sched_meet = pd.DataFrame({"term_code": "202520", "student": "S1", "crn": ["102", "900", "950"],
                               "course": ["EECE 300", "PHYS 210", "HIST 201"], "days": ["TR", "F", "TR"],
                               "start_minute": [600, 600, 650], "end_minute": [675, 650, 700]})
    sec_meet = pd.DataFrame({"term_code": "202520", "crn": ["101", "102", "401"],
                             "days": ["MW", "TR", "MW"], "start_minute": [600, 600, 625],
                             "end_minute": [675, 675, 700]})
    return opts, dec, req, sched, sched_meet, sec_meet


def test_clashes_use_the_request_time_schedule_not_later_grants():
    opts, _, req, sched, sched_meet, sec_meet = clash_tables()
    c = request_time_clashes(opts, req, sched, sched_meet, sec_meet)
    assert c.tolist()[:2] == [0.0, 50.0]  # 101 clash-free; 102 overlaps HIST 201, not EECE 300
    assert np.isnan(c.iloc[2])  # NEW has no meetings yet
    assert c.iloc[3:].isna().all()  # S2: no copied schedule, unknown rather than clash-free


def test_clash_features_are_derived_from_the_request_time_clashes():
    opts, dec, req, sched, sched_meet, sec_meet = clash_tables()
    t = Tables(opts, dec, req, pd.DataFrame({"term_code": [202520]}))
    old = make_frame(t).set_index(["request_id", "option_id"])
    clash = request_time_clashes(opts, req, sched, sched_meet, sec_meet)
    new = make_frame(t, clash_minutes=clash).set_index(["request_id", "option_id"])
    assert old.loc[("r1", "101"), "clash_minutes"] == 50 and old.loc[("r1", "101"), "opt_clash_free"] == 0
    assert new.loc[("r1", "101"), "clash_minutes"] == 0 and new.loc[("r1", "101"), "opt_clash_free"] == 1
    assert new.loc[("r1", "102"), "opt_clash_free"] == 0
    assert new.loc[("r1", "101"), "is_only_clash_free"] == 1
    assert new.loc[("r1", "101"), "n_clash_free_options"] == 1
    # the optimizer's no-clash rule reads the same column, so selection follows the new clashes
    assert free_choice(new.loc["r1"]) == "101" and free_choice(old.loc["r1"]) == "102"


def free_choice(rows):
    ok = rows[~rows["is_new_section_option"].astype(bool)]
    return ok[pd.to_numeric(ok["clash_minutes"], errors="coerce").fillna(0) == 0].index[0]


def test_only_the_request_time_meeting_copies_are_loaded(tmp_path):
    _, _, _, _, sched_meet, _ = clash_tables()
    sched_meet.assign(schedule_provenance=PROVENANCE).to_csv(
        tmp_path / "meetings_without_granted_sections.csv", index=False)
    assert len(load_schedule_meetings(tmp_path)) == 3
    sched_meet.to_csv(tmp_path / "meetings_without_granted_sections.csv", index=False)  # final-style table
    with pytest.raises(ValueError, match="request-time meeting copies"):
        load_schedule_meetings(tmp_path)

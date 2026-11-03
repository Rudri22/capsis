"""The department's request-time data, on small fabricated tables (no student data)."""
import numpy as np
import pandas as pd

from capsis_model.department import DEPARTMENT_FEATURES, department_features
from capsis_model.evaluate import scorers

T = 202610  # its previous term, 202520, is "Spring 2024-2025" in the Resis course table


def frame():
    return pd.DataFrame(dict(
        term_code=T, student=["a", "a", "b", "b", "d"], request_id=["r1", "r1", "r2", "r2", "r3"],
        course="EECE 310", option_id=["10", "NEW", "10", "NEW", "10"], instructor="X",
    ))


def requests():
    return pd.DataFrame(dict(
        request_id=["r1", "r2", "r3"], course="EECE 310", cross_listed_as=np.nan,
        start_time=["2025-05-02 09:00", "2025-05-04 09:00", "2025-05-04 09:00"],
        completion_time=["2025-05-02 09:05", "2025-05-04 09:05", np.nan],
        note_required_course=[True, False, False], n_submissions=[1, 2, 1],
    ))


def decisions(a="placed_requested"):
    return pd.DataFrame(dict(term_code=T, student=["a", "b", "d"], outcome=[a, "rejected", "rejected"],
                             placed_crn=[10 if a.startswith("placed") else np.nan, np.nan, np.nan]))


def dept(a_in_final=True, enrolled=41):
    enr = [("b", 77), ("c", 10), ("a", 77)] + ([("a", 10)] if a_in_final else [])
    return {
        "enrollments": pd.DataFrame([(T, s, c) for s, c in enr], columns=["term_code", "student", "crn"]),
        "overrides": pd.DataFrame(dict(
            term_code=T, student=["x", "a", "b", "b"], course=["EECE 310", "EECE 310", "MATH 201", "EECE 310"],
            crn=[10, 10, 5, 10], override_code=["EA_CAP", "EA_CAP", "EA_CLS", "EA_REQ"],
            activity_date=["2025-05-01 10:00", "2025-05-03 10:00", "2025-05-03 10:00", "2025-05-03 11:00"],
        )),
        "resis_sections": pd.DataFrame(dict(term_code=[T], crn=[10], enrolled=[enrolled], public_limit=[40])),
        "resis_meetings": pd.DataFrame(dict(term_code=[T], crn=[10], group_crns=["10 11"],
                                            group_enrolled=[enrolled + 5], room_capacity=[50])),
        "resis_courses": pd.DataFrame({"course": ["EECE 310"], "Spring 2024-2025 | extra seats given": [5],
                                       "Spring 2024-2025 | requests": [7]}),
    }


def build(**kw):
    a = kw.pop("a", "placed_requested")
    return department_features(frame(), dept(**kw), requests(), decisions(a))


def test_seats_at_form_opening_leave_out_the_students_own_seat():
    f = build()
    assert f["free_seats_at_open"].tolist()[0] == 0  # 40 - (41 - a's own seat)
    assert f["free_seats_at_open"].tolist()[2] == 0  # 40 - (41 - a's placement by staff)
    assert f["room_seats_left_at_open"].tolist()[0] == f["room_seats_left_at_open"].tolist()[2] == 5
    seats = ["free_seats_at_open", "room_seats_left_at_open"]
    assert f.loc[[1, 3], seats].isna().all().all()  # a new section
    assert f.loc[4, seats].isna().all()  # d has no schedule file: unknown


def test_seats_do_not_reveal_the_students_own_decision():
    seats = ["free_seats_at_open", "room_seats_left_at_open"]
    placed, rejected = build(), build(a="rejected")
    assert placed.loc[0, seats].tolist() == rejected.loc[0, seats].tolist()
    # placed by staff but gone from the final schedule: still the same as not placed
    dropped = build(a_in_final=False, enrolled=40)
    assert dropped.loc[0, seats].tolist() == build(a="rejected", a_in_final=False, enrolled=40).loc[0, seats].tolist()


def test_overrides_count_only_earlier_grants_and_never_the_students_own_for_this_course():
    f = build()
    cap, own = f["cap_overrides_before"], f["student_overrides_before"]
    assert cap[0] == 1  # x's grant before a submitted; a's own later grant is not counted
    assert cap[2] == 2  # x's and a's grants, both before b submitted
    assert np.isnan(cap[1])  # a new section has no earlier grants
    assert own[2] == 1  # b's MATH 201 grant, not its EECE 310 one
    assert own[0] == 0
    assert cap[4] == 2 and own[4] == 0  # r3 never finished the form: its start time is used


def test_form_fields_and_last_term_totals():
    f = build()
    assert f["note_required_course"].tolist()[:3:2] == [1.0, 0.0]
    assert f["n_submissions"].tolist()[2] == 2
    assert f["course_extra_seats_prev_term"].eq(5).all() and f["course_capacity_requests_prev_term"].eq(7).all()


def test_department_inputs_reach_every_learned_model():
    sc = {s.name: s for s in scorers(feature_set="transfer", catalogue_features=True, gnn="scratch",
                                     department=True)}
    for name in ("gb_no_graph", "gb_graph", "gnn"):
        assert set(DEPARTMENT_FEATURES) <= set(sc[name].features)
    assert not set(DEPARTMENT_FEATURES) & set(scorers()[1].features)  # default unchanged

"""pytest tests (also runnable with: python tests/test_model.py)."""

import numpy as np
import pandas as pd

from capsis_model import metrics as M
from capsis_model.data import Tables
from capsis_model.evaluate import make_frame
from capsis_model.features import FEATURES, LEAKAGE_COLS, rule_features
from capsis_model.optimizer import OptimizerConfig, solve
from capsis_model.policy import (
    PolicyConfig,
    TermSchedule,
    build_policy_rows,
    ineligible,
    option_value,
    schedule_violations,
    solve_policy,
)
from capsis_model.scorers import RuleBaseline


def test_sunday_idle_time_is_included():
    from capsis_model.policy import _idle

    assert _idle([("U", 540, 600), ("U", 660, 720)]) == 60


def _spec_example():
    # SCRUM-10 worked example: A, B, C request section 1 (1 free seat); D's only option is reject.
    true = pd.Series({"A": "101", "B": "102", "C": "REJECT", "D": "REJECT"})
    pred = pd.Series({"A": "101", "B": "102", "C": "102", "D": "REJECT"})
    req = {"A": "101", "B": "101", "C": "101", "D": "201"}
    tcls = pd.Series({k: M.choice_class(v, req[k]) for k, v in true.items()})
    return true, pred, tcls


def test_spec_worked_example():
    true, pred, tcls = _spec_example()
    viol = pd.Series(0, index=true.index)
    assert M.resolution_rate(pred, viol).mean() == 0.75
    assert M.agreement(pred, true).mean() == 0.75
    pc = M.per_class_agreement(pred, true, tcls)
    assert (
        pc["placed_requested"] == 100 and pc["placed_alternative"] == 100 and pc["rejected"] == 50
    )
    assert round(pc["macro"], 1) == 83.3


def test_choice_classes():
    assert M.choice_class("NEW", "101") == "placed_new_section"
    assert M.choice_class("REJECT", "101") == "rejected"
    assert M.choice_class("101", "101") == "placed_requested"
    assert M.choice_class("102", "101") == "placed_alternative"


def test_no_leakage_columns_in_features():
    assert not (set(FEATURES) & LEAKAGE_COLS)
    assert "student_in_schedule_file" in LEAKAGE_COLS
    assert "student_in_schedule_file" not in FEATURES


def test_default_features_unchanged():
    # catalogue and relative features are opt-in; the default set is the one before them
    from capsis_model.features import FEATURES, RELATIVE, RULES, feature_set

    assert len(FEATURES) == 38 and not set(FEATURES) & (set(RULES) | set(RELATIVE))
    assert feature_set("full")[0] == FEATURES
    assert feature_set("full", catalogue=True)[0] == FEATURES + RULES


def test_command_line_modules_import():
    # the report and CLI are not used by other tests; importing them catches syntax errors early
    import capsis_model.__main__  # noqa: F401
    import capsis_model.report  # noqa: F401


def test_catalogue_rule_features():
    rows = [  # (student, major, class_level, course)
        ("S1", "CCE", 3, "EECE 455"),  # senior standing required, student is E3
        ("S2", "CCE", 4, "EECE 430"),  # prerequisite EECE 330 requested the same term
        ("S2", "CCE", 4, "EECE 330"),
        ("S3", "CCE", 3, "EECE 503X"),  # special topics: not in the catalogue
        ("S4", "MECH", 3, "EECE 330"),  # major outside the ECE programs
    ]
    req = pd.DataFrame(rows, columns=["student", "major", "class_level", "course"]).assign(
        term_code=202520
    )
    o = rule_features(req, req).set_index(["student", "course"])
    assert o.loc[("S1", "EECE 455"), "rule_below_standing"] == 1
    assert o.loc[("S2", "EECE 430"), "rule_requested_own_prerequisite"] == 1
    assert o.loc[("S2", "EECE 330"), "rule_requested_own_prerequisite"] == 0
    assert o.loc[("S2", "EECE 330"), "rule_required_for_major"] == 1
    assert o.loc[("S3", "EECE 503X"), "rule_in_catalogue"] == 0
    assert np.isnan(o.loc[("S3", "EECE 503X"), "rule_needs_senior"])
    assert np.isnan(o.loc[("S4", "EECE 330"), "rule_counts_for_major"])


def test_missing_positive_is_not_trained_as_negative():
    base = {
        "term_code": 202520,
        "student": "S1",
        "term_type": "spring",
        "major": "CCE",
        "error_type": "capacity",
        "course": "EECE 300",
        "days": "MW",
        "is_new_section_option": False,
        "has_petition": False,
        "is_lab": False,
        "is_cross_listed": False,
        "has_student_note": False,
        "note_time_conflict": False,
        "note_graduating": False,
        "note_focus_area": False,
        "is_requested_section": True,
        "class_level": 3,
        "course_level": 300,
        "hours_since_form_open": 1.0,
        "requests_this_term": 1,
        "section": 1,
        "start_minute": 600,
        "duration": 75,
        "capacity": 20,
        "room_capacity": 25,
        "room_slack": 5,
        "sections_of_course": 1,
        "earlier_requests_for_section": 0,
        "demand_pressure": 1.0,
        "clash_minutes": 0,
        "candidate_crn": 101,
    }
    opts = pd.DataFrame(
        [
            dict(base, request_id="placed-missing", label=np.nan),
            dict(base, request_id="rejected", label=np.nan),
        ]
    )
    dec = pd.DataFrame(
        [
            {
                "request_id": "placed-missing",
                "term_code": 202520,
                "train_default": True,
                "outcome": "placed_requested",
            },
            {
                "request_id": "rejected",
                "term_code": 202520,
                "train_default": True,
                "outcome": "rejected",
            },
        ]
    )
    req = pd.DataFrame(
        [
            {
                "request_id": "placed-missing",
                "term_code": 202520,
                "student": "S1",
                "course": "EECE 300",
                "hours_since_form_open": 1.0,
            },
            {
                "request_id": "rejected",
                "term_code": 202520,
                "student": "S1",
                "course": "EECE 300",
                "hours_since_form_open": 2.0,
            },
        ]
    )
    sec = pd.DataFrame({"term_code": [202520]})
    frame = make_frame(Tables(opts, dec, req, sec))
    assert set(frame["request_id"]) == {"rejected"}
    assert frame["label"].tolist() == [0]


def test_bootstrap_and_mcnemar():
    a = np.array([1, 0, 1, 0, 1, 0, 1, 0])
    b = np.ones(8, int)
    ci = M.paired_bootstrap(a, b, n=500)
    assert ci["diff"] == 50 and ci["lo"] > 0
    assert M.mcnemar(a, b)["model_only"] == 4


def test_optimizer_respects_seats_and_clashes():
    f = pd.DataFrame(
        {
            "request_id": ["A", "A", "B", "B", "C", "C"],
            "option_id": ["101", "102", "101", "102", "101", "102"],
            "course": ["X"] * 6,
            "clash_minutes": [0, 0, 0, 30, 0, 0],
        }
    )
    free = pd.Series({101: 1.0, 102: 1.0})
    cfg = OptimizerConfig(max_added_seats=0)
    sol = solve(f, np.array([0.9, 0.1, 0.8, 0.95, 0.7, 0.6]), free, cfg)
    ch = sol[sol["chosen"] == 1]
    assert ch["request_id"].is_unique and len(ch) == 2  # 2 seats, 3 requests
    assert not ((ch["request_id"] == "B") & (ch["option_id"] == "102")).any()  # clash forbidden
    v = M.violations(sol, free, 0)
    assert v["V_cap"] == 0 and v["V_time"] == 0


def test_rule_baseline_catalogue():
    f = pd.DataFrame(
        {
            "term_code": [202520] * 3,
            "class_level": [3, 3, 3],
            "note_graduating": [0, 0, 0],
            "is_requested_section": [1, 1, 1],
            "is_new_section_option": [0, 0, 0],
            "hours_since_form_open": [1.0, 1.0, 1.0],
            "rule_plan_year_gap": [np.nan, 1, np.nan],  # behind plan in a required course
            "rule_violations": [0, 0, 1],  # breaks a catalogue rule
        }
    )
    plain = RuleBaseline().score(f)
    assert plain[0] == plain[1] == plain[2]
    cat = RuleBaseline(catalogue=True).score(f)
    assert cat[1] > cat[0] > cat[2] > 0  # behind plan first, violation last, never ruled out


def test_optimizer_respects_new_section_budget():
    # three courses, each with one request whose only option is a new section; budget of 2
    f = pd.DataFrame(
        {
            "request_id": ["A", "B", "C"],
            "option_id": ["NEW"] * 3,
            "course": ["X", "Y", "Z"],
            "clash_minutes": [0, 0, 0],
        }
    )
    free = pd.Series(dtype=float)
    sol = solve(f, np.array([0.9, 0.8, 0.7]), free, OptimizerConfig(max_new_sections=2))
    assert len(sol.attrs["new"]) == 2 and sol["chosen"].sum() == 2
    assert set(sol.loc[sol["chosen"] == 1, "course"]) == {"X", "Y"}  # highest scores first


def test_policy_rejects_ineligible():
    f = pd.DataFrame(
        {
            "request_id": ["A", "B", "C"],
            "error_type": ["capacity", "prereq", "capacity"],
            "rule_below_standing": [0, 0, 1],
            "rule_requested_own_prerequisite": [0, 0, 0],
        }
    )
    bad = ineligible(f)
    assert set(bad.index) == {"B", "C"}
    assert "senior standing" in bad["C"]


def test_policy_penalty_is_a_score_not_permission_to_override():
    # Preference values alone are not permission: solve_policy separately blocks ineligibility.
    p = pd.DataFrame(
        {"tier": [0, 0], "score": [0.9, 0.2], "ineligible": [True, True], "idle": 0.0, "fill": 0.0}
    )
    v = option_value(p, PolicyConfig())
    assert v[0] > 0 > v[1]  # confident: placed (with an override); unsure: rejected
    assert (option_value(p, PolicyConfig(lean=0)) > 0).all()


def test_policy_prefers_seats_over_new_section():
    # one seat left: the top student takes it, the other goes to an alternative, not a new section
    ts = TermSchedule.__new__(TermSchedule)
    ts.free = pd.Series({101: 1.0, 102: 1.0})
    ts.sections = pd.DataFrame({"course": ["X", "X"], "capacity": [30, 30]}, index=[101, 102])
    rows = pd.DataFrame(
        {
            "request_id": ["A", "A", "B", "B", "B"],
            "student": ["S1", "S1", "S2", "S2", "S2"],
            "option_id": ["101", "NEW", "101", "102", "NEW"],
            "crn": [101, np.nan, 101, 102, np.nan],
            "move_to": [np.nan] * 5,
            "course": ["X"] * 5,
            "tier": [0, 4, 0, 1, 4],
            "value": [3.5, 1.8, 3.4, 3.2, 1.8],
        }
    )
    sol = solve_policy(rows, ts, max_added_seats=0, cfg=PolicyConfig())
    ch = sol[sol["chosen"] == 1].set_index("request_id")["option_id"]
    assert ch.to_dict() == {"A": "101", "B": "102"} and sol.attrs["new"] == []


def _one_student_two_requests():
    """Student S holds EECE 311 in CRN 201 (Mon 10:00). Request A wants CRN 101 (Mon 10:00): only
    possible by moving 201 to 202 (Tue 10:00). Request B wants CRN 102 (Tue 10:00)."""
    ts = TermSchedule.__new__(TermSchedule)
    ts.sections = pd.DataFrame(
        {
            "course": ["X", "Y", "EECE 311", "EECE 311"],
            "c": ["X", "Y", "EECE 311", "EECE 311"],
            "section": [1, 1, 1, 2],
            "capacity": [30, 30, 30, 30],
        },
        index=[101, 102, 201, 202],
    )
    mon, tue = ("M", 600, 650), ("T", 600, 650)
    ts.meets = {101: [mon], 102: [tue], 201: [mon], 202: [tue]}
    ts.student = {
        "S": pd.DataFrame(
            {
                "crn": [201],
                "course": ["EECE 311"],
                "c": ["EECE 311"],
                "days": ["M"],
                "start_minute": [600],
                "end_minute": [650],
            }
        )
    }
    ts.free = pd.Series({101: 5.0, 102: 5.0, 201: 5.0, 202: 5.0})
    ts.requested = {}
    frame = pd.DataFrame(
        {
            "request_id": ["A", "A", "B", "B"],
            "student": ["S"] * 4,
            "course": ["X", "X", "Y", "Y"],
            "option_id": ["101", "NEW", "102", "NEW"],
            "score": [0.9, 0.1, 0.9, 0.1],
            "clash_minutes": [np.nan] * 4,
            "is_requested_section": [1, 0, 1, 0],
            "major": ["CCE"] * 4,
            "class_level": [3] * 4,
            "error_type": ["capacity"] * 4,
            "rule_below_standing": [0] * 4,
            "rule_requested_own_prerequisite": [0] * 4,
            "rule_focus_area": [0] * 4,
            "rule_required_for_major": [1] * 4,
        }
    )
    return ts, frame


def test_policy_keeps_one_students_choices_compatible():
    ts, frame = _one_student_two_requests()
    cfg = PolicyConfig()
    rows = build_policy_rows(frame, ts, cfg)
    move = rows[(rows["request_id"] == "A") & rows["move_to"].eq(202)]
    assert len(move) == 1  # A is offered: move EECE 311 to 202, then place in 101
    sol = solve_policy(rows, ts, max_added_seats=5, cfg=cfg)
    ch = sol[sol["chosen"] == 1].set_index("request_id")
    both = ch.loc["A", "move_to"] == 202 and ch.loc["B", "crn"] == 102
    assert not both  # 202 and 102 both meet Tuesday 10:00
    assert schedule_violations(sol, ts).sum() == 0
    # the independent check catches the clash if both are forced
    sol["chosen"] = 0
    sol.loc[move.index, "chosen"] = 1
    sol.loc[(sol["request_id"] == "B") & (sol["crn"] == 102), "chosen"] = 1
    assert schedule_violations(sol, ts).to_dict() == {"A": 1, "B": 1}


def test_optimizer_respects_shared_room():
    # 101 and 102 meet in one room with 1 free seat: only one of the three students fits
    f = pd.DataFrame(
        {
            "request_id": ["A", "B", "C"],
            "option_id": ["101", "102", "101"],
            "course": ["X"] * 3,
            "clash_minutes": [0, 0, 0],
        }
    )
    free = pd.Series({101: 2.0, 102: 2.0})
    rooms = {(101, 102): 1}
    sol = solve(f, np.array([0.9, 0.8, 0.7]), free, OptimizerConfig(max_added_seats=5), rooms=rooms)
    assert sol["chosen"].sum() == 1
    assert M.violations(sol, free, 5, rooms=rooms)["V_cap"] == 0
    sol["chosen"] = 1
    assert M.violations(sol, free, 5, rooms=rooms)["V_cap"] == 2


if __name__ == "__main__":
    import sys

    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                fails += 1
                print("FAIL", name, e)
    sys.exit(fails)

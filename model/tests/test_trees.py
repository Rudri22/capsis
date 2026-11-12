"""Decision trees on one row per request, on small fabricated tables (no student data)."""
import json

import numpy as np
import pandas as pd

from capsis_model import data as data_module
from capsis_model.data import DEV_TERMS, TEST_TERM, Tables, option_ids, staff_opened_sections
from capsis_model.evaluate import make_frame
from capsis_model.trees import (
    Encoder,
    _groups_folds,
    harder_cases,
    input_columns,
    load_frame,
    request_table,
    run,
    student_bootstrap,
)


def frame():
    rows = []
    for rid, term, outcome, asked_alts in (("r1", DEV_TERMS[0], "placed_requested", 0),
                                           ("r2", DEV_TERMS[-1], "placed_alternative", 2),
                                           ("r3", TEST_TERM, "placed_requested", 0),
                                           ("r4", DEV_TERMS[0], "not_placed", 1)):
        for opt, asked in (("10", True), ("11", False), ("NEW", False)):
            rows.append(dict(request_id=rid, term_code=term, student=f"S-{rid}", outcome=outcome,
                             option_id=opt, is_requested_section=asked, major="CCE",
                             error_type="capacity", class_level=3, has_petition=False,
                             n_clash_free_alternatives=asked_alts if asked else 9,
                             clash_minutes=0 if asked else 50))
    return pd.DataFrame(rows)


def decisions():
    return pd.DataFrame({"request_id": ["r1", "r2", "r3", "r4"],
                         "section_from": ["assumed_requested", "staff_note", None, None],
                         "label_source": ["staff_note", "schedule", "staff_note", "schedule"]})


def test_one_row_per_labelled_development_request_with_the_asked_section_inputs():
    t = request_table(frame(), decisions())
    assert list(t.index) == ["r1", "r2"]  # locked term and unlabelled outcomes left out
    assert t["decision"].tolist() == ["requested section", "another section"]
    assert t["asked_n_clash_free_alternatives"].tolist() == [0, 2]  # from the requested row
    assert t["asked_clash_minutes"].tolist() == [0, 0]
    assert t["label_flagged"].tolist() == [True, True]  # assumed section; schedule-only label
    assert "decision" not in input_columns(t) and "student" not in input_columns(t)


def test_encoder_keeps_missing_values_and_folds_rare_categories_into_other():
    t = pd.DataFrame({"major": ["CCE"] * 12 + ["MECH", None], "has_petition": ["True"] * 13 + ["False"],
                      "class_level": [3.0] * 13 + [np.nan]})
    x = Encoder().fit(t, ["major", "has_petition", "class_level"]).transform(t)
    assert list(x.columns) == ["major=CCE", "major=other", "has_petition", "class_level"]
    assert x["major=other"].tolist()[-2:] == [1.0, 1.0]  # rare value and missing value
    assert x["has_petition"].tolist()[-1] == 0.0 and np.isnan(x["class_level"].iloc[-1])


def synthetic_table(n=240, seed=0):
    """Staff give the requested section when there is no other clash-free section, else move."""
    rng = np.random.default_rng(seed)
    alts = rng.integers(0, 3, n)
    t = pd.DataFrame({
        "term_code": np.where(np.arange(n) < n // 2, DEV_TERMS[0], DEV_TERMS[-1]),
        "student": [f"S-{i}" for i in range(n)],
        "major": rng.choice(["CCE", "ECE", "CSE"], n),
        "class_level": rng.integers(1, 5, n).astype(float),
        "asked_n_clash_free_alternatives": alts.astype(float),
        "decision": np.where(alts == 0, "requested section", "another section"),
        "label_flagged": rng.random(n) < 0.2,
    }, index=[f"r{i}" for i in range(n)])
    return t


def test_run_finds_the_rule_and_writes_the_report(tmp_path):
    res = run(synthetic_table(), tmp_path, depths=(1, 2, 3), leaf=5)
    for fold in ("dev-crossfit", "dev-forward", "dev-backward"):
        assert res["folds"][fold]["models"]["tree"]["accuracy"] == 100.0
        assert res["folds"][fold]["tree_first_split"][0] == "asked_n_clash_free_alternatives"
    assert res["folds"]["dev-crossfit"]["models"]["tree"]["requests"] == 240
    assert (tmp_path / "report.md").exists() and (tmp_path / "tree_rules.txt").exists()
    assert "asked_n_clash_free_alternatives" in (tmp_path / "tree_rules.txt").read_text()
    preds = pd.read_csv(tmp_path / "predictions.csv")
    assert set(preds["term_code"]) <= set(DEV_TERMS)
    assert json.loads((tmp_path / "results.json").read_text())["final_tree"]["depth"] == 1


# --- regressions from the review -------------------------------------------------------------



def option_tables(term=DEV_TERMS[0]):
    """EECE 300 lists sections 101 and 102; staff later opened 103 for r1 (new section). Nobody
    asked for 103 on the form, so it did not exist at form close. 102 was also used for a
    new-section placement (r3) but r2 asked for it, so it was listed already."""
    base = {
        "term_code": term, "term_type": "spring", "major": "CCE", "error_type": "capacity",
        "course": "EECE 300", "days": "MW", "has_petition": False, "is_lab": False,
        "is_cross_listed": False, "has_student_note": False, "note_time_conflict": False,
        "note_graduating": False, "note_focus_area": False, "class_level": 3, "course_level": 300,
        "requests_this_term": 1, "section": 1, "start_minute": 600, "duration": 75,
        "room_capacity": 25, "room_slack": 5, "sections_of_course": 3,
        "earlier_requests_for_section": 0, "demand_pressure": 1.0, "clash_minutes": 0,
    }
    rows = []
    placed = {"r1": "NEW", "r2": "102", "r3": "NEW"}
    for rid, hours in (("r1", 1.0), ("r2", 2.0), ("r3", 3.0)):
        for crn, cap in ((101, 20), (102, 20), (103, 0), (None, None)):
            oid = "NEW" if crn is None else str(crn)
            rows.append(dict(base, request_id=rid, student=f"S-{rid}", candidate_crn=crn,
                             capacity=cap, hours_since_form_open=hours,
                             is_new_section_option=crn is None, is_requested_section=crn == 101,
                             label=int(oid == placed[rid])))
    opts = pd.DataFrame(rows)
    opts["option_id"] = option_ids(opts)
    dec = pd.DataFrame({"request_id": ["r1", "r2", "r3"], "term_code": term, "train_default": True,
                        "outcome": ["placed_new_section", "placed_requested", "placed_new_section"],
                        "placed_crn": [103, 102, 102]})
    req = pd.DataFrame({"request_id": ["r1", "r2", "r3", "r9"], "term_code": term,
                        "student": ["S-r1", "S-r2", "S-r3", "S-r9"], "course": "EECE 300",
                        "requested_crn": [101, 102, 101, 101],
                        "hours_since_form_open": [1.0, 2.0, 3.0, 0.5]})  # r9: unlabelled request
    return Tables(opts, dec, req, pd.DataFrame({"term_code": [term]}))


def test_sections_opened_after_the_form_are_not_options():
    t = option_tables()
    assert staff_opened_sections(t.decisions, t.requests) == {(DEV_TERMS[0], "103")}
    kept = make_frame(t, drop_opened=True)
    assert "103" not in set(kept["option_id"]) and "102" in set(kept["option_id"])
    assert kept["sections_of_course"].eq(2).all() and kept["n_existing_options"].eq(2).all()
    # without the removal, the zero-capacity opened section pulls the asked section's
    # capacity_rel above 1 (the leak the review found)
    leaky = make_frame(t).set_index(["request_id", "option_id"])
    clean = kept.set_index(["request_id", "option_id"])
    assert leaky.loc[("r1", "101"), "capacity_rel"] > 1 and clean.loc[("r1", "101"), "capacity_rel"] == 1


def test_submit_rank_counts_every_form_request_not_only_labelled_ones():
    f = make_frame(option_tables(), drop_opened=True).drop_duplicates("request_id")
    # r9 (unlabelled) submitted first, so r1 is second of four, not first of three
    assert f.set_index("request_id")["submit_rank"].to_dict() == {"r1": 0.5, "r2": 0.75, "r3": 1.0}


def test_load_frame_keeps_only_development_terms(monkeypatch):
    dev, test = option_tables(DEV_TERMS[0]), option_tables(TEST_TERM)
    both = Tables(*(pd.concat([getattr(dev, n), getattr(test, n)], ignore_index=True)
                    for n in ("options", "decisions", "requests", "sections")))
    monkeypatch.setattr(data_module, "load", lambda _: both)
    frame, decisions = load_frame("unused")
    assert set(frame["term_code"]) == {DEV_TERMS[0]} and set(decisions["term_code"]) == {DEV_TERMS[0]}
    assert "103" not in set(frame["option_id"])  # opened section removed here too


def test_no_outcome_or_label_column_is_an_input():
    t = request_table(frame().assign(label=1, placed_crn="10", has_override=True), decisions())
    leaks = {"outcome", "label", "placed_crn", "has_override", "label_source", "section_from"}
    assert not leaks & set(input_columns(t))


def test_crossfit_never_puts_a_students_requests_on_both_sides():
    t = synthetic_table(240)
    t["student"] = [f"S-{i // 3}" for i in range(240)]  # three requests per student
    for a, b in _groups_folds(t, 5, seed=0):
        assert not set(t["student"].iloc[a]) & set(t["student"].iloc[b])


def season_table(n=320, seed=1):
    """The rule flips between seasons; 70 students request in both terms."""
    t = synthetic_table(n, seed)
    t["student"] = [f"S-{i % (n - 70)}" for i in range(n)]
    t["term_type"] = np.where(t["term_code"] == DEV_TERMS[0], "spring", "fall")
    flip = (t["term_code"] == DEV_TERMS[-1]) == (t["asked_n_clash_free_alternatives"] == 0)
    t["decision"] = np.where(flip, "another section", "requested section")
    return t


def test_students_in_both_terms_stay_on_one_side_of_every_split():
    t = season_table()
    both = t.groupby("student")["term_code"].nunique()
    assert (both == 2).sum() == 70
    for a, b in _groups_folds(t, 5, seed=0):
        assert not set(t["student"].iloc[a]) & set(t["student"].iloc[b])


def test_season_models_are_compared_with_the_combined_model_on_the_same_requests(tmp_path):
    from capsis_model.data import TERM_NAMES
    from capsis_model.trees import season_comparison

    t = season_table()
    sc = season_comparison(t, depths=(1, 2, 3), leaf=5, weighting="none", seed=0)
    spring, fall = TERM_NAMES[DEV_TERMS[0]], TERM_NAMES[DEV_TERMS[-1]]
    s = sc["seasons"]
    assert s[spring]["requests"] + s[fall]["requests"] == s["Both terms"]["requests"] == len(t)
    for season in (spring, fall):  # each season's own model learns its rule exactly
        assert s[season]["models"]["tree"]["per_season"]["accuracy"] == 100.0
    assert set(s["Both terms"]["per_season_minus_combined"]) == {"tree", "forest"}
    res = run(t, tmp_path, depths=(1, 2, 3), leaf=5)
    assert "One model for both seasons" in (tmp_path / "report.md").read_text()
    assert res["season_comparison"]["seasons"]["Both terms"]["requests"] == len(t)


def test_harder_cases_need_a_known_schedule():
    t = pd.DataFrame({"student_registered_sections": [3.0, np.nan, 2.0],
                      "asked_n_clash_free_alternatives": [1.0, 2.0, 0.0],
                      "asked_section_listed": [1.0, 1.0, 1.0], "n_clash_free_options": [2, 3, 1]})
    assert harder_cases(t).tolist() == [True, False, False]


def test_student_bootstrap_moves_a_students_requests_together():
    a, b = np.zeros(6), np.array([1, 1, 1, 0, 0, 0])
    d = student_bootstrap(a, b, np.array(["s1"] * 3 + ["s2"] * 3), n=500)
    assert d["diff"] == 50.0 and d["lo"] == 0.0 and d["hi"] == 100.0  # only 2 clusters


def test_gb_evaluation_also_removes_opened_sections_unless_asked(monkeypatch, tmp_path):
    import pytest

    from capsis_model import evaluate as ev

    seen = []

    def stop(t, clash_minutes=None, drop_opened=False):
        seen.append(drop_opened)
        raise RuntimeError("stop after the frame is requested")

    monkeypatch.setattr(ev, "load", lambda _: option_tables())
    monkeypatch.setattr(ev, "make_frame", stop)
    for keep in (False, True):
        with pytest.raises(RuntimeError, match="stop"):
            ev.run("unused", str(tmp_path), keep_opened_sections=keep)
    assert seen == [True, False]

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
    assert list(x.columns) == ["major=CCE", "major=other", "major=unknown", "has_petition",
                               "class_level"]
    assert x["major=other"].tolist()[-2:] == [1.0, 0.0]  # rare known value only
    assert x["major=unknown"].tolist()[-2:] == [0.0, 1.0]  # the blank, not merged into other
    assert x["has_petition"].tolist()[-1] == 0.0 and np.isnan(x["class_level"].iloc[-1])


def test_encoder_keeps_unknown_apart_from_other_however_rare():
    t = pd.DataFrame({"error_type": ["capacity"] * 12 + ["major"] * 3 + [None, "", "nan"]})
    enc = Encoder().fit(t, ["error_type"])
    x = enc.transform(t)
    assert x["error_type=other"].sum() == 3  # the three major restrictions
    assert x["error_type=unknown"].sum() == 3  # NaN, empty and "nan" text are all blank
    assert (x[["error_type=capacity", "error_type=other", "error_type=unknown"]].sum(axis=1) == 1).all()
    # no blanks in training: no unknown column; a blank at prediction time is neither level
    enc = Encoder().fit(t.iloc[:15], ["error_type"])
    y = enc.transform(pd.DataFrame({"error_type": [None]}))
    assert "error_type=unknown" not in y and y.sum(axis=1).iloc[0] == 0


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


def test_form_only_crns_are_fixed_or_removed_before_any_input():
    t = option_tables()
    # EECE 300 really has 101 and 102; a student typed 991 (not a section). EECE 500 has one real
    # section, 501; r9 typed 591 for it.
    extra = []
    for rid in ("r1", "r2", "r3"):
        extra.append(dict(t.options[t.options["request_id"] == rid].iloc[0], candidate_crn=991,
                          option_id="991", is_requested_section=False, label=0, capacity=np.nan))
    opts = pd.concat([t.options, pd.DataFrame(extra)], ignore_index=True)
    sections = pd.DataFrame({
        "term_code": DEV_TERMS[0], "crn": [101, 102, 103, 991],
        "course": "EECE 300", "listed_in_schedule": [True, True, True, False],
        "unlisted_sources": ["", "", "", "request"]})
    kept = make_frame(Tables(opts, t.decisions, t.requests, sections), drop_opened=True)
    assert "991" not in set(kept["option_id"]) and kept["sections_of_course"].eq(2).all()

    from capsis_model.data import typo_corrections
    one = pd.DataFrame({"term_code": DEV_TERMS[0], "crn": [501, 591], "course": "EECE 500",
                        "listed_in_schedule": [True, False], "unlisted_sources": ["", "request"]})
    assert typo_corrections(one, {(DEV_TERMS[0], "591")}) == {(DEV_TERMS[0], "591"): "501"}
    assert typo_corrections(sections, {(DEV_TERMS[0], "991")}) == {}  # two real sections: no guess


def test_an_unknown_asked_section_in_a_single_section_course_is_that_section():
    t = option_tables()
    o = t.options[t.options["option_id"].isin(["101", "NEW"])].copy()  # one real section
    o.loc[o["request_id"] == "r2", "is_requested_section"] = False  # r2 typed a wrong CRN
    o.loc[o["request_id"] == "r2", "label"] = (o.loc[o["request_id"] == "r2", "option_id"] == "101").astype(int)
    dec = t.decisions.copy()
    dec.loc[dec["request_id"] == "r2", ["outcome", "placed_crn"]] = ["placed_alternative", 101]
    f = make_frame(Tables(o, dec, t.requests, t.sections), drop_opened=True)
    r2 = f[f["request_id"] == "r2"].set_index("option_id")
    assert bool(r2.at["101", "is_requested_section"]) and r2["outcome"].eq("placed_requested").all()


def test_a_traced_typed_crn_makes_that_section_the_asked_one(monkeypatch):
    from capsis_model import evaluate as evaluate_module

    t = option_tables()
    o = t.options.copy()
    o.loc[o["request_id"].isin(["r1", "r2"]), "is_requested_section"] = False  # both typed a typo
    dec = t.decisions.copy()
    dec.loc[dec["request_id"] == "r2", "outcome"] = "placed_alternative"
    monkeypatch.setattr(evaluate_module, "TYPED_CRN_FIXES",
                        {"r1": ("901", "102"), "r2": ("902", "102"), "r3": ("903", "555")})
    f = make_frame(Tables(o, dec, t.requests, t.sections), drop_opened=True)
    asked = f[f["is_requested_section"].astype(bool)].set_index("request_id")["option_id"]
    assert asked["r1"] == "102" and asked["r2"] == "102"
    assert asked["r3"] == "101"  # "555" is not one of r3's sections: left as it was
    out = f.drop_duplicates("request_id").set_index("request_id")["outcome"]
    assert out["r2"] == "placed_requested"  # placed in the section meant
    assert out["r1"] == "placed_new_section"  # a new section stays a new section


def test_any_section_request_placed_in_a_matching_section_is_granted_as_asked(monkeypatch):
    from capsis_model import evaluate as evaluate_module

    t = option_tables()  # every section meets MW; r2 is placed in 102
    o = t.options.copy()
    o.loc[o["request_id"] == "r2", "is_requested_section"] = False  # r2 named no section
    dec = t.decisions.copy()
    dec.loc[dec["request_id"] == "r2", "outcome"] = "placed_alternative"

    def outcome(rules):
        monkeypatch.setattr(evaluate_module, "ANY_SECTION_REQUESTS", rules)
        f = make_frame(Tables(o, dec, t.requests, t.sections), drop_opened=True)
        r2 = f[f["request_id"] == "r2"]
        assert not r2["is_requested_section"].astype(bool).any()  # no section becomes the asked one
        return r2["outcome"].iloc[0]

    assert outcome({"r2": None}) == "placed_requested"
    assert outcome({"r2": "W"}) == "placed_requested"  # asked for "Wednesday", got an MW section
    assert outcome({"r2": "F"}) == "placed_alternative"  # asked for "Friday", got MW
    assert outcome({}) == "placed_alternative"


def test_unknown_clashes_are_not_counted_as_clash_free():
    t = option_tables()
    t.options.loc[t.options["request_id"] == "r2", "clash_minutes"] = np.nan  # r2: schedule unknown
    f = make_frame(t, drop_opened=True).set_index(["request_id", "option_id"])
    cols = ["opt_clash_free", "n_clash_free_options", "n_clash_free_alternatives",
            "is_only_clash_free"]
    assert f.loc[("r2", "102"), cols].isna().all()
    assert f.loc[("r1", "101"), "opt_clash_free"] == 1 and f.loc[("r1", "101"), "n_clash_free_options"] == 2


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
    assert s[spring]["requests"] + s[fall]["requests"] == s["All terms"]["requests"] == len(t)
    for season in (spring, fall):  # each season's own model learns its rule exactly
        assert s[season]["models"]["tree"]["per_season"]["accuracy"] == 100.0
    assert set(s["All terms"]["per_season_minus_combined"]) == {"tree", "forest"}
    res = run(t, tmp_path, depths=(1, 2, 3), leaf=5)
    assert "One model for both seasons" in (tmp_path / "report.md").read_text()
    assert res["season_comparison"]["seasons"]["All terms"]["requests"] == len(t)


def test_inputs_dropped_in_cleaning_are_not_model_inputs(tmp_path):
    from capsis_model.cleaning import DROPPED_INPUTS

    t = synthetic_table().assign(**{c: 0 for c in DROPPED_INPUTS}, rule_below_standing=0)
    cols = input_columns(t)
    assert not set(DROPPED_INPUTS) & set(cols) and "rule_below_standing" in cols
    res = run(t, tmp_path, depths=(1, 2), leaf=5)
    assert res["config"]["dropped_inputs"] == sorted(DROPPED_INPUTS)


def test_asked_clash_free_flags_are_dropped_but_minutes_and_alternatives_stay():
    t = synthetic_table()
    t["asked_clash_minutes"] = np.where(np.arange(len(t)) % 2, 150.0, 0.0)
    t["asked_opt_clash_free"] = (t["asked_clash_minutes"] == 0).astype(float)
    t["asked_n_clash_free_alternatives"] = 0.0
    t["asked_is_only_clash_free"] = t["asked_opt_clash_free"]
    cols = input_columns(t)
    assert "asked_clash_minutes" in cols and "asked_opt_clash_free" not in cols
    assert "asked_n_clash_free_alternatives" in cols and "asked_is_only_clash_free" not in cols
    t["asked_capacity_rel"] = 1.0
    t["asked_time_rank"] = 0.5
    cols = input_columns(t)
    assert "asked_capacity_rel" not in cols and "asked_time_rank" in cols
    t["asked_cap_overrides_before"] = 0.0
    t["asked_fill_at_open"] = 0.5
    cols = input_columns(t)
    assert "asked_cap_overrides_before" not in cols and "asked_fill_at_open" in cols
    t["asked_section_listed"] = 1.0
    assert "asked_section_listed" not in input_columns(t)
    early = ["course_extra_seats_prev_term", "course_capacity_requests_prev_term", "is_cross_listed",
             "has_student_note", "note_time_conflict", "note_graduating", "note_focus_area",
             "note_required_course"]
    assert not set(early) & set(input_columns(t.assign(**{c: 0 for c in early})))
    assert "term_type" not in input_columns(t.assign(term_type="fall"))


def test_electives_use_a_years_3_to_4_window_and_are_never_late():
    from capsis_model.cleaning import elective_year_gap

    f = pd.DataFrame({
        # required behind plan; electives in E2, E3, E4, GR; graduate courses outside the
        # program in E2 and E4; another major's 400-level course; elective with no year;
        # unknown major
        "rule_plan_year_gap": [1.0] + [np.nan] * 9,
        "class_level": [4, 2, 3, 4, 5, 2, 4, 3, np.nan, 4],
        "course_level": [400, 400, 400, 400, 600, 600, 700, 400, 400, 600],
        "rule_counts_for_major": [1, 1, 1, 1, 1, 0, 0, 0, 1, np.nan],
        "rule_required_for_major": [1, 0, 0, 0, 0, 0, 0, 0, 0, np.nan],
    })
    f["major"] = ["CCE"] * 9 + [None]
    gap = elective_year_gap(f)["rule_plan_year_gap"].tolist()
    assert gap[:8] == [1.0, -1.0, 0.0, 0.0, 0.0, -1.0, 0.0, 0.0]  # another major's course: elective
    assert np.isnan(gap[8]) and np.isnan(gap[9])  # no year; blank major
    mech = pd.DataFrame({"rule_plan_year_gap": [np.nan, np.nan], "class_level": [1, np.nan],
                         "course_level": [200, 300], "rule_counts_for_major": [np.nan, np.nan],
                         "rule_required_for_major": [np.nan, np.nan], "major": ["MECH", "MECH"]})
    gap = elective_year_gap(mech)["rule_plan_year_gap"].tolist()
    assert gap[0] == -2.0 and np.isnan(gap[1])  # a MECH E1 takes it as an elective, early


def test_special_topics_take_their_rules_from_banner_per_term(tmp_path):
    from capsis_model.cleaning import DROPPED_INPUTS, special_topics_rules

    banner = tmp_path / "special_topics_banner.csv"
    pd.DataFrame({
        "term_code": [DEV_TERMS[-1], DEV_TERMS[0]], "course": ["EECE 503G", "EECE 798K"],
        "title": ["a", "b"], "n_prerequisite_groups": [1, 3], "prerequisites": ["x", "y"],
        "restrictions": ["May not be enrolled as the following Classifications: Freshman",
                         "Must be enrolled in one of the following Classifications: Graduate"],
        "source": ["u", "v"]}).to_csv(banner, index=False)
    nan = np.nan
    f = pd.DataFrame({
        "term_code": [DEV_TERMS[-1], DEV_TERMS[0], DEV_TERMS[0], DEV_TERMS[-1]],
        "course": ["EECE 503G", "EECE 798K", "EECE 503G", "EECE 430"],
        "class_level": [3, 4, 3, 3], "rule_in_catalogue": [0.0, 0.0, 0.0, 1.0],
        "rule_n_prerequisites": [nan, nan, nan, 1.0], "rule_has_corequisite": [nan, nan, nan, 0.0],
        "rule_needs_senior": [nan, nan, nan, 0.0], "rule_below_standing": [nan, nan, nan, 0.0]})
    out = special_topics_rules(f, banner)
    cols = ["rule_n_prerequisites", "rule_has_corequisite", "rule_needs_senior",
            "rule_below_standing"]
    assert out.loc[0, cols].tolist() == [1.0, 0.0, 0.0, 0.0]  # only freshmen excluded
    assert out.loc[1, cols].tolist() == [3.0, 0.0, 1.0, 0.0]  # graduate only: senior; E4 is not below
    assert out.loc[2, cols].isna().all()  # 503G in a term missing from the file: blank, not 0
    assert out.loc[3, "rule_n_prerequisites"] == 1.0  # regular courses untouched
    assert "rule_in_catalogue" in DROPPED_INPUTS


def test_banner_classifications_map_to_years():
    from capsis_model.cleaning import lowest_allowed_level

    must = "Must be enrolled in one of the following Classifications: "
    assert lowest_allowed_level(must + "Engineering 9,10,11 Engineering 6,7,8") == 3
    assert lowest_allowed_level(must + "Graduate Engineering 9,10,11") == 4
    assert lowest_allowed_level(must + "Ph.D Graduate Engineering 6,7,8 Engineering 9,10,11") == 3
    assert lowest_allowed_level("May not be enrolled as the following Classifications: Freshman") == 0
    assert lowest_allowed_level("") == 0
    assert lowest_allowed_level(must + "Engineering 3,4,5") is None  # not mapped: stays blank


def test_other_major_students_take_eece_courses_outside_their_program():
    from capsis_model.cleaning import PROGRAM_INPUTS, other_major_program

    f = pd.DataFrame({"major": ["MECH", None, "NA", "CCE"],
                      **{c: [np.nan, np.nan, np.nan, 1.0] for c in PROGRAM_INPUTS}})
    out = other_major_program(f)
    assert out.loc[0, PROGRAM_INPUTS].tolist() == [0.0, 0.0, 0.0]  # MECH: outside their program
    assert out.loc[1:2, PROGRAM_INPUTS].isna().all().all()  # blank majors stay blank
    assert out.loc[3, PROGRAM_INPUTS].tolist() == [1.0, 1.0, 1.0]  # known values untouched


def test_staff_typed_requests_count_as_one_submission():
    from capsis_model.cleaning import staff_typed_submissions

    r = pd.DataFrame({"staff_added": [True, False, True], "n_submissions": [0, 2, 1]})
    assert staff_typed_submissions(r)["n_submissions"].tolist() == [1, 2, 1]


def test_staff_typed_blanks_are_filled_only_from_the_students_own_records():
    from capsis_model.cleaning import fill_staff_typed

    r = pd.DataFrame({
        "request_id": ["a", "b", "c", "d", "e", "a2"],
        "term_code": [DEV_TERMS[0]] * 5 + [DEV_TERMS[-1]],
        "academic_year": ["2024-25"] * 5 + ["2025-26"],
        "student": ["S-a", "S-b", "S-c", "S-d", "S-e", "S-a"],
        "staff_added": [True] * 5 + [False],
        "major": [None] * 5 + ["CSE"], "class_code": [None] * 5 + ["E4"],
        "class_level": [np.nan] * 5 + [4.0],
    })
    e = pd.DataFrame({"term_code": DEV_TERMS[0], "student": ["S-a", "S-b", "S-c", "S-d"],
                      "class_code_registrar": ["E3", "E3", "E3", "E2"],
                      "major_registrar": ["ECMP", "EECE", "ECMP", "ECMP"]})
    e.loc[3, "student"] = "S-e"  # S-e: registrar only; S-d: no record at all
    r.loc[4, "student"] = "S-e"
    out = fill_staff_typed(r, e).set_index("request_id")
    programs = pd.DataFrame({"major": ["CCE", "ECE", "CSE"],
                             "course": ["EECE 340", "EECE 340", "EECE 490"]})
    r2 = r.assign(course=["EECE 340"] * 6)
    resolved = fill_staff_typed(r2, e, programs).set_index("request_id")
    assert resolved.at["c", "major"] == "CCE"  # ECMP + a course only in the CCE plan
    assert pd.isna(fill_staff_typed(r.assign(course="EECE 999"), e, programs)
                   .set_index("request_id").at["c", "major"])  # in neither plan: stays blank
    # S-a's later-term form (CSE, E4) is never used: the registrar's same-term code gives E3 and
    # ECMP leaves the major blank (decision 71)
    assert pd.isna(out.at["a", "major"]) and out.at["a", "class_code"] == "E3"
    assert (out.at["b", "major"], out.at["b", "class_code"]) == ("ECE", "E3")  # registrar EECE
    assert pd.isna(out.at["c", "major"]) and out.at["c", "class_code"] == "E3"  # ECMP stays blank
    assert pd.isna(out.at["d", "class_code"])  # nothing known about S-d
    assert out.at["e", "class_code"] == "E2" and out.at["e", "class_level"] == 2


def test_staff_typed_fill_uses_the_same_terms_form_and_never_a_later_term():
    from capsis_model.cleaning import fill_staff_typed

    r = pd.DataFrame({
        "request_id": ["typed", "own", "later"],
        "term_code": [DEV_TERMS[0], DEV_TERMS[0], DEV_TERMS[-1]],
        "academic_year": ["2024-25", "2024-25", "2025-26"],
        "student": "S-a", "staff_added": [True, False, False],
        "major": [None, "CCE", "CSE"], "class_code": [None, "E2", "E4"],
        "class_level": [np.nan, 2.0, 4.0]})
    out = fill_staff_typed(r, None).set_index("request_id")
    assert (out.at["typed", "major"], out.at["typed", "class_code"]) == ("CCE", "E2")
    # prefix invariance: removing every later term leaves the earlier rows unchanged
    earlier = fill_staff_typed(r[r["term_code"] == DEV_TERMS[0]], None).set_index("request_id")
    assert earlier.loc["typed"].equals(out.loc["typed"])


def test_load_frame_applies_the_cleaning_rules(monkeypatch):
    from capsis_model import cleaning

    seen = []
    monkeypatch.setattr(data_module, "load", lambda _: option_tables())
    monkeypatch.setattr(cleaning, "apply", lambda frame: seen.append(len(frame)) or frame)
    load_frame("unused")
    assert seen  # every tree table goes through the cleaning step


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


def test_capacity_is_the_resis_public_limit_except_eece_442_sections_5_to_8():
    from capsis_model.cleaning import fill_capacity
    # 13172 / 13173: missing from the schedule; 11424: schedule 30, RESIS 25; 99999: not in RESIS;
    # 13150: published with 0 seats; 13651: EECE 442 section 5 (RESIS 0, schedule 26); last: NEW
    opts = pd.DataFrame({"term_code": [202610] * 7,
                         "candidate_crn": [13172.0, 13173.0, 11424.0, 99999.0, 13150.0, 13651.0, np.nan],
                         "capacity": [np.nan, np.nan, 30.0, 40.0, 18.0, 26.0, np.nan]})
    resis = pd.DataFrame({"term_code": [202610] * 5, "crn": [13172, 13173, 11424, 13150, 13651],
                          "public_limit": [19, 10, 25, 0, 0]})
    out = fill_capacity(opts, resis)["capacity"].tolist()
    assert out[:6] == [19.0, 10.0, 25.0, 40.0, 0.0, 26.0]
    assert np.isnan(out[6])  # the new-section option has no CRN
    assert fill_capacity(opts, None)["capacity"].isna().sum() == 3


def test_coreq_pairs_are_the_banner_confirmed_links_only():
    from capsis_model.features import _paired
    assert _paired("EECE 310L", 202610) == {"EECE 310"} and "EECE 310L" in _paired("EECE 310", 202610)
    assert _paired("EECE 321", 202520) == {"EECE 321L", "EECE 330"}
    assert _paired("EECE 410L", 202520) == {"EECE 321L", "EECE 311"}
    # no requisite link on Banner: not pairs any more
    assert not _paired("EECE 230", 202520) and not _paired("EECE 290", 202520)
    assert "EECE 430L" not in _paired("EECE 430", 202520) and not _paired("EECE 655", 202610)
    assert _paired("EECE 310L", 202710) == {"EECE 310"}  # a term not in the file: all terms' links


def test_section_ranks_run_0_to_1_whatever_the_section_count():
    from capsis_model.features import relative_features

    # r1: three sections, two tied earliest; r2: two sections at the same time; r3: one section
    opts = pd.DataFrame({
        "request_id": ["r1", "r1", "r1", "r1", "r2", "r2", "r3"],
        "term_code": 202610, "course": "EECE 330",
        "is_new_section_option": [False, False, False, True, False, False, False],
        "start_minute": [480, 480, 660, np.nan, 570, 570, 600],
        "earlier_requests_for_section": [2, 6, 0, np.nan, 3, 1, 4],
        "capacity": [20, 20, 20, np.nan, 30, 30, 25],
        "course_seats_published": [60, 60, 60, 60, 60, 60, 25],
    })
    requests = pd.DataFrame({"request_id": ["r1", "r2", "r3"], "term_code": 202610,
                             "course": "EECE 330", "hours_since_form_open": [1.0, 2.0, 3.0]})
    o = relative_features(opts, requests)
    assert o["time_rank"].tolist()[:3] == [0.25, 0.25, 1.0] and np.isnan(o["time_rank"].iloc[3])
    assert o["time_rank"].tolist()[4:6] == [0.5, 0.5] and np.isnan(o["time_rank"].iloc[6])
    assert o["fill_rank"].tolist()[:3] == [0.5, 1.0, 0.0] and o["fill_rank"].tolist()[4:6] == [1.0, 0.0]
    assert np.isnan(o["fill_rank"].iloc[6])


def test_room_space_counts_every_section_in_the_room_tightest_meeting():
    from capsis_model.cleaning import room_space

    # 11416 (EECE 490-1, 30 seats) shares its 60-seat lecture room with 11445 (EECE 690-1, 5 seats)
    # and has a 40-seat lab alone; 13651 (EECE 442-5: RESIS 0, schedule 26) shares an 80-seat room
    # with 13652 (RESIS 0, not an option); 11999 has no room in RESIS; the last row is NEW
    opts = pd.DataFrame({"term_code": [202610] * 4, "candidate_crn": [11416.0, 13651.0, 11999.0, np.nan],
                         "capacity": [30.0, 26.0, 20.0, np.nan], "room_slack": [30.0, 54.0, 5.0, np.nan]})
    resis = pd.DataFrame({"term_code": 202610, "crn": [11416, 11445, 13651, 13652, 11999],
                          "public_limit": [30, 5, 0, 0, 20]})
    meetings = pd.DataFrame({"term_code": 202610, "crn": [11416, 11416, 13651],
                             "room_capacity": [60, 40, 80],
                             "group_crns": ["11416 11445", np.nan, "13651 13652"]})
    out = room_space(opts, resis, meetings)["room_slack"].tolist()
    assert out[0] == 10.0  # lecture 60 - (30 + 5) = 25, lab 40 - 30 = 10: the lab is tighter
    assert out[1] == 54.0  # EECE 442-5 keeps its schedule capacity (26); the other 0 takes no seat
    assert np.isnan(out[2]) and np.isnan(out[3])  # no room size in RESIS; the new-section option
    assert room_space(opts, None, meetings)["room_slack"].tolist()[:3] == [30.0, 54.0, 5.0]


def test_hand_entered_rows_are_staff_added_and_ranked_in_the_middle():
    from capsis_model.cleaning import hand_entered_rank, mark_hand_entered

    req = pd.DataFrame({"start_time": ["2024-11-20 09:00", np.nan], "completion_time": [np.nan, np.nan],
                        "staff_added": [False, False]})
    assert mark_hand_entered(req)["staff_added"].tolist() == [False, True]
    f = pd.DataFrame({"submit_rank": [0.2, np.nan]})
    assert hand_entered_rank(f)["submit_rank"].tolist() == [0.2, 0.5]


def test_year_of_a_staff_typed_request_from_the_override_logs_registrar_code():
    from capsis_model.cleaning import fill_staff_typed

    req = pd.DataFrame({"request_id": ["r1"], "term_code": [202520], "student": ["S-1"], "course": ["EECE 230"],
                        "staff_added": [True], "major": ["MECH"], "class_code": [np.nan],
                        "class_level": [np.nan], "academic_year": ["2024-25"]})
    ov = pd.DataFrame({"term_code": [202520, 202520, 202610], "student": "S-1",
                       "class_code_registrar": ["E1", "E1", "E2"]})
    out = fill_staff_typed(req, None, None, ov)
    assert out.at[0, "class_code"] == "E1" and out.at[0, "class_level"] == 1
    mixed = ov.assign(class_code_registrar=["E1", "E2", "E2"])  # two codes that term: no guess
    assert pd.isna(fill_staff_typed(req, None, None, mixed).at[0, "class_level"])


def test_a_vague_answer_fills_only_inputs_that_agree_across_the_sections_it_can_mean(monkeypatch):
    from capsis_model import trees as trees_module

    t = option_tables()
    o = t.options.copy()
    o.loc[o["request_id"] == "r2", "is_requested_section"] = False  # r2 wrote "MW", no CRN
    o["room_slack"] = [5.0, 9.0, 5.0, np.nan] * 3  # 101 and 103 agree, 102 does not
    o["outcome"] = o["request_id"].map(t.decisions.set_index("request_id")["outcome"])
    monkeypatch.setattr(trees_module, "ASKED_AMONG", {"r2": ("crns", ["101", "103"])})
    r = request_table(o, t.decisions)
    assert r.at["r2", "asked_room_slack"] == 5.0
    monkeypatch.setattr(trees_module, "ASKED_AMONG", {"r2": ("crns", ["101", "102"])})
    assert np.isnan(request_table(o, t.decisions).at["r2", "asked_room_slack"])


def test_quick_course_grouped_run_without_flagged_labels(tmp_path):
    from capsis_model.trees import summary

    t = synthetic_table()
    t["course"] = [f"EECE {300 + i % 8}" for i in range(len(t))]
    t["label_flagged"] = [i % 7 == 0 for i in range(len(t))]
    res = run(t, tmp_path, depths=(1, 2), leaf=5, group_by="course", quick=True,
              train_without_flagged=True)
    assert set(res["folds"]["dev-crossfit"]["models"]) == {"majority", "tree"}  # tree only
    assert "season_comparison" not in res and "forest_importance_top" not in res
    assert "course" not in res["config"]["inputs"]  # an identifier, never an input
    assert 0 <= res["folds"]["dev-crossfit"]["tree_train_accuracy"] <= 100
    line = summary(res)
    assert line.startswith("TREE  k-fold test") and "train" in line
    text = (tmp_path / "report.md").read_text()
    assert "left out of training" in text and "no course is in both" in text
    for a, b in _groups_folds(t, 5, 0, "course"):
        assert not set(t.iloc[a]["course"]) & set(t.iloc[b]["course"])


def test_a_section_opened_after_the_form_is_a_new_section():
    from capsis_model.cleaning import opened_after_form

    T = 202710
    dec = pd.DataFrame({"term_code": T, "request_id": ["r1", "r2", "r3"], "placed_crn": [506.0, 462.0, 419.0],
                        "outcome": ["placed_alternative", "placed_alternative", "placed_requested"]})
    req = pd.DataFrame({"term_code": T, "requested_crn": [419, 419, 419],
                        "start_time": ["2026-04-29 08:00", "2026-05-02 09:00", "2026-05-06 12:00"]})
    resis = pd.DataFrame({"term_code": T, "crn": [506, 462, 419], "public_limit": [0, 0, 18],
                          "enrolled": [20, 25, 18]})
    ov = pd.DataFrame({"term_code": T, "crn": [506, 506, 462, 419],
                       "activity_date": ["2026-05-26", "2026-09-04", "2026-04-27", "2026-05-30"]})
    out = opened_after_form(dec, req, resis, ov)["outcome"].tolist()
    # 506: 0 seats, nobody asked, first override after the form closed -> new section;
    # 462: 0 seats but an override before the form opened -> it existed; 419: published seats
    assert out == ["placed_new_section", "placed_alternative", "placed_requested"]


def test_any_section_rules_cover_named_sections_and_blank_staff_rows(monkeypatch):
    from capsis_model import evaluate as evaluate_module

    t = option_tables()  # r2 is placed in 102
    o = t.options.copy()
    o.loc[o["request_id"] == "r2", "is_requested_section"] = False
    dec = t.decisions.copy()
    dec.loc[dec["request_id"] == "r2", "outcome"] = "placed_alternative"

    def outcome(rules, req=t.requests):
        monkeypatch.setattr(evaluate_module, "ANY_SECTION_REQUESTS", rules)
        f = make_frame(Tables(o, dec, req, t.sections), drop_opened=True)
        return f[f["request_id"] == "r2"]["outcome"].iloc[0]

    assert outcome({"r2": ["101", "102"]}) == "placed_requested"  # placed in a named section
    assert outcome({"r2": ["101"]}) == "placed_alternative"  # named 101 only
    typed = t.requests.assign(staff_added=[False, True, False, False],
                              requested_crn_raw=["101", None, "101", "101"])
    assert outcome({}, typed) == "placed_requested"  # staff typed it, no section named


def test_room_size_fixes():
    from capsis_model.cleaning import fix_room_sizes

    m = pd.DataFrame({"room": ["ARCH 101", "BECHTA 212"], "room_capacity": [35, 60],
                      "group_enrolled": [44, 48], "seats_left_in_room": [-9, 12]})
    out = fix_room_sizes(m)
    assert out["room_capacity"].tolist() == [45, 60] and out["seats_left_in_room"].tolist() == [1, 12]


def test_course_unmet_room_counts_each_shared_room_once():
    from capsis_model.department import joint_room_left

    # two sections in one shared room with 10 seats left: 10 extra students, not 20
    assert joint_room_left({1: ["lec"], 2: ["lec"]}, {"lec": 10}) == 10
    # separate rooms: their seats add up
    assert joint_room_left({1: ["a"], 2: ["b"]}, {"a": 10, "b": 6}) == 16
    # a shared lecture with 30 left, but each section's own lab has 4 and 3 left: the labs limit
    assert joint_room_left({1: ["lec", "lab1"], 2: ["lec", "lab2"]},
                           {"lec": 30, "lab1": 4, "lab2": 3}) == 7
    assert np.isnan(joint_room_left({1: []}, {}))  # no known room
    # without room identities the largest single section's room left is used: never invents seats
    t = option_tables()
    o = t.options.copy()
    o["outcome"] = o["request_id"].map(t.decisions.set_index("request_id")["outcome"])
    o["room_seats_left_at_open"] = o["option_id"].map({"101": 3.0, "102": 5.0, "103": -2.0})
    o["course_seats_published"] = 40.0
    o["course_total_requests_per_seat"] = 12 / 40
    assert request_table(o, t.decisions)["course_unmet_room"].tolist() == [7.0, 7.0, 7.0]


def test_mild_weights_sit_between_none_and_balanced():
    from capsis_model.trees import _weights

    y = pd.Series(["requested section"] * 8 + ["rejected"] * 2)
    bal, mild = _weights(y, "balanced"), _weights(y, "mild")
    assert _weights(y, "none") is None
    # rejected weight / requested weight, for shares 0.2 vs 0.8
    assert abs(bal[-1] / bal[0] - 4.0) < 1e-9 and abs(mild[-1] / mild[0] - 2.0) < 1e-9
    assert abs(mild.mean() - 1.0) < 1e-9


def test_final_test_trains_on_development_terms_and_scores_the_locked_term_once(tmp_path):
    import pytest

    from capsis_model.trees import final_test

    t = synthetic_table()
    t.loc[t.index[: len(t) // 4], "term_code"] = TEST_TERM  # a quarter plays the locked term
    res = final_test(t, tmp_path, depths=(1, 2), leaf=5, quick=True)
    assert res["config"]["test_term"] == TEST_TERM
    assert sum(res["test_decisions"].values()) == len(t) // 4
    assert sum(res["train_decisions"].values()) == len(t) - len(t) // 4
    tree = res["models"]["tree"]
    assert {"accuracy", "balanced_accuracy", "macro_f1", "weighted_f1", "kappa", "mcc", "precision",
            "confusion"} <= set(tree)
    assert (tmp_path / "final_report.md").exists() and (tmp_path / "final_predictions.csv").exists()
    with pytest.raises(SystemExit, match="tested once"):
        final_test(t, tmp_path, depths=(1, 2), leaf=5, quick=True)


def test_a_new_section_outcome_puts_the_positive_label_on_new():
    t = option_tables()
    o = t.options.copy()
    o["label"] = (o["option_id"] == "102").astype(int)  # positive on a section, as the pipeline left it
    dec = t.decisions.copy()
    dec.loc[dec["request_id"] == "r2", "outcome"] = "placed_new_section"
    f = make_frame(Tables(o, dec, t.requests, t.sections), drop_opened=True)
    r2 = f[f["request_id"] == "r2"].set_index("option_id")["label"]
    assert r2["NEW"] == 1 and r2.drop("NEW").eq(0).all()


def test_new_section_is_recommended_only_above_the_bar():
    from sklearn.tree import DecisionTreeClassifier

    from capsis_model.trees import recommend

    x = pd.DataFrame({"v": [0, 0, 0, 0, 1, 1, 1, 1, 1, 1]})
    y = ["new section"] * 3 + ["another section"] + ["new section"] * 6  # leaf v=0: 75%, v=1: 100%
    m = DecisionTreeClassifier(max_depth=1, min_samples_leaf=1).fit(x, y)
    probe = pd.DataFrame({"v": [0, 1]})
    assert list(recommend(m, probe, bar=0.7)) == ["new section", "new section"]
    assert list(recommend(m, probe, bar=0.8)) == ["another section", "new section"]

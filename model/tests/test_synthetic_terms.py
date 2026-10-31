"""Schedule, leakage and harness contracts for the multi-term synthetic suite."""
import numpy as np
import pandas as pd
import pytest
import torch

from capsis_model.data import Tables
from capsis_model.evaluate import make_frame
from capsis_model.features import FEATURES, feature_set
from src.graph import Encoder, build_graph
from src.synthetic_terms import EVALUATION_TERMS, TRAIN_TERMS, _term, overlap, term_folds


@pytest.fixture(scope="module", params=[(TRAIN_TERMS[0], 1), (EVALUATION_TERMS[0], 11)])
def tables(request):
    return _term(*request.param, seed=42)


def test_terms_and_new_section_coverage(tables):
    req, opt = tables["requests"], tables["options"]
    assert len(req) == 600 and len(opt) == 2400
    assert req.request_id.is_unique
    assert req.term_code.str.startswith("SYN-").all()
    assert req.outcome.eq("placed_new_section").any()
    positives = opt.groupby("request_id").label.sum()
    expected = req.set_index("request_id").outcome.ne("rejected").astype(int)
    pd.testing.assert_series_equal(positives.sort_index(), expected.sort_index(), check_names=False)
    chosen_physical = opt[opt.label.eq(1) & opt.candidate_crn.ne("NEW")]
    assert chosen_physical.clash_minutes.eq(0).all()
    assert chosen_physical.free_seats_at_request.ge(1).all()
    for df in tables.values():
        assert df.data_source.eq("synthetic").all()
        assert df.provenance.eq("invented_scenario").all()


def test_weekly_schedules_and_clashes_are_consistent(tables):
    schedules = tables["enrollment_meetings"]
    by_student = {}
    for sid, group in schedules.groupby("student"):
        assert len(group) == 4 and group.course.is_unique
        meetings = list(zip(group.days, group.start_minute, group.end_minute, strict=True))
        assert all(overlap(a, b) == 0 for i, a in enumerate(meetings) for b in meetings[i + 1:])
        by_student[sid] = meetings
    for o in tables["options"].itertuples(index=False):
        if o.candidate_crn == "NEW":
            continue
        actual = sum(overlap((o.days, o.start_minute, o.start_minute + o.duration), m)
                     for m in by_student[o.student])
        assert o.clash_minutes == actual


def test_history_rebuilds_opening_registrations_and_seats(tables):
    active = set()
    history = tables["registration_history"]
    assert set(history.action) == {"add", "drop"}
    assert history.activity_date.max() < tables["requests"].start_time.min()
    for r in history.itertuples(index=False):
        key = (r.student, r.crn)
        if r.action == "add":
            assert key not in active
            active.add(key)
        else:
            assert key in active
            active.remove(key)
    schedules = tables["enrollments"]
    assert active == set(zip(schedules.student, schedules.crn, strict=True))
    expected = schedules.crn.value_counts()
    seats = tables["seat_snapshots"].set_index("crn")
    assert seats.enrolled.eq(expected.reindex(seats.index).fillna(0)).all()


def test_all_harness_features_can_be_computed(tables):
    raw = tables["options"].copy()
    from capsis_model.features import BOOLEAN

    for col in BOOLEAN:
        raw[col] = raw[col].astype(bool)
    frame = make_frame(Tables(raw, tables["decisions"], tables["requests"], tables["sections"]))
    assert len(frame) == 2400
    for cols in (FEATURES, feature_set("transfer", True)[0]):
        assert set(cols) <= set(frame.columns)
        numeric = frame[cols].select_dtypes(include="number")
        assert not np.isinf(numeric.to_numpy()).any()
    assert not set(FEATURES) & {"enrollment_post_decision", "outcome", "label", "target_crn"}


def test_registration_edges_connect_schedules_without_labels(tables):
    options, schedules = tables["options"], tables["enrollment_meetings"]
    g = build_graph(options, Encoder().fit(options), registrations=schedules)
    forward = g.data["student", "registered", "section"].edge_index
    reverse = g.data["section", "has_student", "student"].edge_index
    assert forward.shape[1] == len(schedules)
    assert torch.equal(forward.flip(0), reverse)
    assert g.data["student"].num_nodes == schedules.student.nunique()
    for store in g.data.stores:
        assert "label" not in store and "y" not in store
    real = schedules.assign(data_source="real")
    with pytest.raises(ValueError, match="synthetic schedules only"):
        build_graph(options, Encoder().fit(options), registrations=real)


def test_several_separate_evaluation_terms():
    assert len(TRAIN_TERMS) == 10 and len(EVALUATION_TERMS) == 3
    assert set(TRAIN_TERMS).isdisjoint(EVALUATION_TERMS)
    folds = term_folds()
    assert len(folds) == 3
    for train, evaluate in folds:
        assert set(train) == set(TRAIN_TERMS)
        assert set(train).isdisjoint(evaluate)
        assert len(evaluate) == 1

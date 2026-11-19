"""Leakage counterexamples and failure checks for the recommended rerun."""

import json
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from capsis_model import trees
from capsis_model.__main__ import main
from capsis_model.data import DEV_TERMS, TEST_TERM
from capsis_model.safe_training import FEATURES, fold_plan, load_form_table, run_form_only


@pytest.fixture
def source(tmp_path):
    clean = tmp_path / "clean"
    clean.mkdir()
    requests, labels = [], []
    for i in range(60):
        term = DEV_TERMS[i % len(DEV_TERMS)]
        row = dict(
            request_id=f"r{i}",
            term_code=term,
            student=f"student-{i}",
            course="X",
            major="CCE" if i % 2 else "ECE",
            class_raw="E3",
            error_type="capacity",
            staff_added=False,
            n_submissions=1,
            start_time="2025-01-01T09:00:00Z",
            completion_time="2025-01-01T09:05:00Z",
            enrollment_post_decision=999,
        )
        requests.append(row)
        labels.append(
            {k: row[k] for k in ("request_id", "term_code", "student", "course")}
            | {
                "outcome": "placed_requested" if i % 2 else "rejected",
                "label_source": "staff_note",
                "section_from": "note_crn",
            }
        )
    requests.append(dict(requests[0], request_id="protected", term_code=TEST_TERM))
    labels.append(dict(labels[0], request_id="protected", term_code=TEST_TERM))
    pd.DataFrame(requests).to_csv(clean / "requests.csv", index=False)
    pd.DataFrame(labels).to_csv(clean / "decisions.csv", index=False)
    return clean


def test_form_features_ignore_outcomes_and_post_decision_sources(source):
    table, audit = load_form_table(source)
    assert set(FEATURES) <= set(table)
    assert "enrollment_post_decision" not in table
    assert TEST_TERM not in set(table.term_code)
    assert audit["labelled_requests"] == 60
    # Invalid extra exports must not be opened by the guarded input builder.
    for filename in ["options.csv", "sections.csv", "enrollments.csv", "overrides.csv"]:
        (source / filename).write_text("NOT A VALID CSV")
    labels = pd.read_csv(source / "decisions.csv")
    labels["outcome"] = labels.outcome.map(
        {"rejected": "placed_requested", "placed_requested": "rejected"}
    )
    labels.to_csv(source / "decisions.csv", index=False)
    changed, _ = load_form_table(source)
    pd.testing.assert_frame_equal(table[list(FEATURES)], changed[list(FEATURES)])


def test_staff_added_answers_are_excluded_without_final_record_backfill(source):
    req = pd.read_csv(source / "requests.csv")
    req.loc[req.request_id.eq("r0"), "staff_added"] = True
    req.to_csv(source / "requests.csv", index=False)
    table, audit = load_form_table(source)
    assert "r0" not in table.index
    assert audit["excluded_staff_or_undated_requests"] == 1


def test_outer_and_inner_groups_are_disjoint_and_forward_has_no_later_terms(source):
    table, _ = load_form_table(source)
    for evaluation, _, train, test, _ in fold_plan(table, 0):
        assert not set(train.student) & set(test.student)
        assert not set(train.index) & set(test.index)
        if evaluation == "forward-term":
            assert train.term_code.max() < test.term_code.min()
        for a, b in trees._groups_folds(train, 5, 0):
            assert not set(train.iloc[a].student) & set(train.iloc[b].student)


def test_forward_split_purges_students_seen_in_target_term(source):
    table, _ = load_form_table(source)
    earlier = table[table.term_code.eq(DEV_TERMS[0])].index[0]
    later = table[table.term_code.eq(DEV_TERMS[-1])].index[0]
    table.loc[earlier, "student"] = table.loc[later, "student"]
    plan = fold_plan(table, 0)
    assert any(purged > 0 for name, _, _, _, purged in plan if name == "forward-term")


def test_preflight_never_fits_and_records_all_checks(source, tmp_path):
    with patch.object(trees, "fit_predict", side_effect=AssertionError("must not fit")):
        result = run_form_only(source, tmp_path / "preflight", preflight_only=True)
    assert result["evaluations"] == {}
    manifest = json.loads((tmp_path / "preflight/manifest.json").read_text())
    assert manifest["source_sha256_before"] == manifest["source_sha256_after"]


def test_synthetic_rerun_saves_models_and_refuses_to_overwrite(source, tmp_path):
    out = tmp_path / "run"
    result = run_form_only(source, out, depths=(2,), quick=True)
    assert (out / "models.joblib").exists()
    assert result["config"]["features"] == list(FEATURES)
    predictions = pd.read_csv(out / "predictions.csv")
    cross = predictions[predictions.evaluation.eq("student-crossfit")]
    assert cross.request_id.is_unique and len(cross) == 60
    with pytest.raises(ValueError, match="fresh"):
        run_form_only(source, out, preflight_only=True)


def test_encoder_never_learns_validation_only_categories():
    train = pd.DataFrame(
        {"major": ["CCE"] * 12, "class_raw": ["E3"] * 12, "error_type": ["capacity"] * 12}
    )
    validation = pd.DataFrame(
        {"major": ["UNSEEN"], "class_raw": ["UNSEEN"], "error_type": ["UNSEEN"]}
    )
    enc = trees.Encoder().fit(train, list(FEATURES))
    result = enc.transform(validation)
    assert not any("UNSEEN" in key for key in result)
    assert enc.levels["major"] == ["CCE"]


def test_depth_selection_uses_the_deployed_recommendation_rule(source):
    table, _ = load_form_table(source)
    with patch.object(trees, "recommend", wraps=trees.recommend) as recommend:
        trees.pick_depth(table, list(FEATURES), (2,), 5, "none", 0)
    assert recommend.call_count > 0


@pytest.mark.parametrize(
    "extra",
    [["--department"], ["--schedules", "anything"], ["--final"], ["--not-placed-as-rejected"]],
)
def test_old_unsafe_flags_are_blocked_before_any_data_is_read(extra, monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["capsis_model", "trees", "--clean", "unused", "--out", "unused", *extra]
    )
    with patch.object(trees, "load_frame", side_effect=AssertionError("must not read")):
        with pytest.raises(SystemExit) as error:
            main()
    assert error.value.code == 2


def test_legacy_evaluate_requires_explicit_reconstruction_acknowledgement(monkeypatch):
    monkeypatch.setattr(
        sys, "argv", ["capsis_model", "evaluate", "--clean", "unused", "--out", "unused"]
    )
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 2


def test_invalid_threshold_stops_before_fitting(source, tmp_path):
    with pytest.raises(ValueError, match="threshold"):
        run_form_only(source, tmp_path / "bad", new_section_bar=np.nan)


def test_changed_inputs_since_preflight_stop_before_fitting(source, tmp_path):
    run_form_only(source, tmp_path / "preflight", preflight_only=True)
    expected = json.loads((tmp_path / "preflight/manifest.json").read_text())[
        "source_sha256_before"
    ]
    with (source / "requests.csv").open("a") as f:
        f.write("\n")
    with patch.object(trees, "fit_predict", side_effect=AssertionError("must not fit")):
        with pytest.raises(ValueError, match="since the approved preflight"):
            run_form_only(source, tmp_path / "changed", expected_source_hashes=expected)

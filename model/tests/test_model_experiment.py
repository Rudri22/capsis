"""Checks for nested selection boundaries and its deployed recommendation rule."""

import hashlib
import json
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.tree import DecisionTreeClassifier

from capsis_model import trees
from capsis_model.data import DEV_TERMS, TEST_TERM
from capsis_model.form_features import PROFILES, add_context
from capsis_model.model_experiment import (
    Setting,
    matrix_metrics,
    recommendation_codes,
    run_nested,
    select_setting,
    transfer_plan,
)
from capsis_model.safe_training import load_form_table


@pytest.fixture
def source(tmp_path):
    clean = tmp_path / "clean"
    clean.mkdir()
    requests, decisions = [], []
    for i in range(60):
        row = dict(
            request_id=f"r{i}",
            term_code=DEV_TERMS[i % 3],
            student=f"s{i}",
            course=f"EECE {200 + (i % 5) * 100}",
            major="CCE",
            class_raw="E3",
            error_type="capacity",
            staff_added=False,
            start_time="2025-01-01T09:00:00Z",
            completion_time="2025-01-01T09:05:00Z",
            n_submissions=1,
        )
        requests.append(row)
        decisions.append(
            {k: row[k] for k in ("request_id", "term_code", "student", "course")}
            | dict(
                outcome=list(trees.DECISIONS)[i % 4],
                label_source="staff_note",
                section_from="note_crn",
            )
        )
    pd.DataFrame(requests).to_csv(clean / "requests.csv", index=False)
    pd.DataFrame(decisions).to_csv(clean / "decisions.csv", index=False)
    return clean


@pytest.mark.parametrize("bar", [0.7, 0.85])
@pytest.mark.parametrize("classes", [trees.ORDER, trees.ORDER[:2], ["new section"]])
def test_cached_recommendation_exactly_matches_deployed_rule(bar, classes):
    x = pd.DataFrame({"x": np.arange(40)})
    y = [classes[i % len(classes)] for i in range(40)]
    model = DecisionTreeClassifier(max_depth=2, random_state=0).fit(x, y)
    codes = recommendation_codes(model, model.predict_proba(x), bar)
    actual = np.asarray(trees.ORDER)[codes]
    np.testing.assert_array_equal(actual, trees.recommend(model, x, bar=bar))


def test_confusion_summary_uses_all_four_classes():
    truth = ["requested section", "rejected", "rejected"]
    guess = ["requested section", "requested section", "rejected"]
    result = matrix_metrics(confusion_matrix(truth, guess, labels=trees.ORDER))
    assert result["macro_f1"] == pytest.approx(
        f1_score(truth, guess, labels=trees.ORDER, average="macro", zero_division=0) * 100
    )
    assert result["accuracy"] == pytest.approx(200 / 3)
    with pytest.raises(ValueError, match="nonempty"):
        matrix_metrics(np.zeros((4, 4)))


def test_selection_never_fits_validation_categories(source):
    table = add_context(load_form_table(source)[0])
    table["requested_course_form"] = [f"unique-{i}" for i in range(len(table))]
    original = trees.Encoder.fit
    seen = []

    def checked(encoder, training, columns):
        seen.append(set(training.index))
        assert len(training) < len(table)
        return original(encoder, training, columns)

    candidates = [Setting("form-course", 2, 5, "none", 0.7)]
    with patch.object(trees.Encoder, "fit", checked):
        chosen, selection = select_setting(table, candidates=candidates)
    assert chosen == candidates[0] and len(seen) == 5
    assert selection["ranked"][0]["metrics"]["requests"] == len(table)
    bad = table.copy()
    bad.loc[bad.index[0], "term_code"] = TEST_TERM
    with pytest.raises(ValueError, match="development"):
        select_setting(bad, candidates=candidates)


def test_course_transfer_purges_validation_students(source):
    table = add_context(load_form_table(source)[0])
    table.loc[table.index[1], "student"] = table.iloc[0].student
    plan = transfer_plan(table, 0)
    assert any(purged > 0 for _, _, _, _, purged in plan)
    for _, _, train, test, _ in plan:
        assert not set(train.course) & set(test.course)
        assert not set(train.student) & set(test.student)


def test_nested_outputs_keep_every_request_and_record_effective_splits(source, tmp_path):
    out = tmp_path / "nested"
    candidates = [Setting("form-normalized", 2, 5, "none", 0.7)]
    result = run_nested(source, out, references=False, candidates=candidates)
    frame = pd.read_csv(out / "predictions.csv")
    cross = frame[frame.evaluation.eq("student-crossfit")]
    assert len(cross) == 60 and cross.request_id.is_unique
    assert len(result["evaluations"]) == 7
    table = load_form_table(source)[0]
    for split in json.loads((out / "folds.json").read_text()):
        a = table.loc[split["train_request_ids"]]
        b = table.loc[split["validation_request_ids"]]
        assert not set(a.student) & set(b.student)
        if split["evaluation"] == "forward-term":
            assert a.term_code.max() < b.term_code.min()
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["input_sha256_before"] == manifest["input_sha256_after"]
    for name, digest in manifest["output_sha256"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == digest
    assert set(result["refit"]["setting"]) == {"profile", "depth", "leaf", "weighting", "bar"}
    assert PROFILES[result["refit"]["setting"]["profile"]]
    with pytest.raises(ValueError, match="fresh"):
        run_nested(source, out)
    with pytest.raises(ValueError, match="frozen"):
        run_nested(source, tmp_path / "changed", expected_source_hashes={})

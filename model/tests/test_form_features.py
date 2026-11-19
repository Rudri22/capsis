import numpy as np
import pandas as pd
import pytest

from capsis_model.form_features import PROFILES, add_context, reported_level


@pytest.mark.parametrize(
    "text,level", [("E2 going to E3", 3), ("E3", 3), ("Current E4", 4), ("GR", 5), ("PhD", 6)]
)
def test_requested_term_level_is_a_stateless_form_parse(text, level):
    assert reported_level(text) == level


def test_unknown_does_not_become_zero_or_an_inferred_elective_year():
    assert np.isnan(reported_level("not recorded"))
    table = pd.DataFrame(
        {"course": ["EECE 310L", "EECE 503X", "unknown"], "class_raw": ["E3", "GR", "unknown"]},
        index=["a", "b", "c"],
    )
    result = add_context(table)
    assert list(result.index) == list(table.index)
    assert result.course_level_form.iloc[:2].tolist() == [300, 500]
    assert result.course_lab_suffix_form.iloc[:2].tolist() == [1, 0]
    assert result.course_topic_suffix_form.iloc[:2].tolist() == [0, 1]
    assert np.isnan(result.course_level_form.iloc[2])


def test_outcomes_and_other_requests_cannot_affect_form_features():
    row = pd.DataFrame(
        {
            "major": ["CCE"],
            "class_raw": ["E2 going to E3"],
            "error_type": ["capacity"],
            "course": ["EECE 310"],
            "decision": ["rejected"],
        }
    )
    changed = pd.concat(
        [row.assign(decision="new section"), row.assign(course="EECE 798X")], ignore_index=True
    )
    columns = list(PROFILES["form-course"])
    pd.testing.assert_series_equal(
        add_context(row).iloc[0][columns], add_context(changed).iloc[0][columns]
    )

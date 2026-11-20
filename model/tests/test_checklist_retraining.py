"""Cohort lock and chronological student exclusion for paired checklist training."""

import pandas as pd
import pytest

from capsis_model.checklist_retraining import forward_partitions, freeze_cohort


def test_frozen_original_labels_and_cohort_cannot_silently_change():
    table = pd.DataFrame(
        {
            "term_code": [202610, 202620],
            "student": ["a", "b"],
            "decision": ["requested section", "rejected"],
        },
        index=["r1", "r2"],
    )
    saved = table.reset_index(names="request_id").assign(fold="dev-crossfit")
    assert freeze_cohort(table.iloc[::-1], saved).index.tolist() == ["r1", "r2"]
    with pytest.raises(ValueError, match="targets"):
        freeze_cohort(table.assign(decision="new section"), saved)
    with pytest.raises(ValueError, match="cohort"):
        freeze_cohort(table.iloc[:1], saved)
    with pytest.raises(ValueError, match="development"):
        freeze_cohort(table.assign(term_code=202710), saved)


def test_forward_partitions_use_only_earlier_terms_and_purge_returning_students():
    table = pd.DataFrame(
        {
            "term_code": [202520] * 3 + [202610] * 3 + [202620],
            "student": ["a", "b", "c", "a", "d", "e", "d"],
        }
    )
    partitions = list(forward_partitions(table))
    assert [p[0] for p in partitions] == ["202610", "202620"]
    for _, train, test, _ in partitions:
        assert train.term_code.max() < test.term_code.min()
        assert not set(train.student) & set(test.student)
    assert partitions[0][3] == 1
    assert partitions[1][3] == 1

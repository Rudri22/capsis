from copy import deepcopy

import pytest

from capsis_model.priority_review import DECISIONS, assess_fold, assess_report, markdown


def fold(matrix):
    return {
        "test_decisions": dict(zip(DECISIONS, map(sum, matrix), strict=True)),
        "models": {"tree": {"confusion": matrix, "requests": sum(map(sum, matrix))}},
    }


def test_course_intentions_do_not_count_section_changes_as_lost_courses():
    data = fold([[471, 55, 8, 2], [147, 57, 4, 1], [45, 16, 93, 1], [12, 3, 1, 14]])
    result = assess_fold(data)
    assert result["historical_type_disagreements"] == 295
    c = result["priority_1_course_intentions"]
    assert (c["historical_grant_labels"], c["model_grant_predictions"]) == (900, 912)
    assert (c["both_grant"], c["both_reject"]) == (896, 14)
    assert (c["model_grant_historical_reject"], c["model_reject_historical_grant"]) == (16, 4)
    assert result["review_queue_counts"]["different_positive_action_types"] == 275
    assert result["overall_quality_verdict"] == "not_established"
    assert result["priority_2_section_balance"]["status"] == "not_measurable_from_decision_types"


def test_preferences_are_compared_within_the_same_common_granted_cohort():
    result = assess_fold(fold([[3, 1, 0, 2], [2, 1, 0, 0], [1, 0, 1, 0], [5, 0, 0, 1]]))
    p = result["priority_3_requested_section_intentions"]
    assert p["common_granted_cohort"] == 9
    assert p["historical_requested_labels"] == 4  # Excludes two model denials.
    assert p["model_requested_predictions"] == 6  # Excludes five historical rejections.


@pytest.mark.parametrize(
    "matrix",
    [
        [[1]],
        [[0] * 4 for _ in range(4)],
        [[-1, 0, 0, 0]] + [[0] * 4 for _ in range(3)],
        [[0.5, 0, 0, 0]] + [[0] * 4 for _ in range(3)],
        [[True, 0, 0, 0]] + [[0] * 4 for _ in range(3)],
    ],
)
def test_invalid_counts_are_rejected(matrix):
    with pytest.raises(ValueError):
        assess_fold(fold(matrix))


def test_mislabeled_confusion_order_cannot_silently_change_the_comparison():
    data = fold([[1, 0, 0, 0], [0, 2, 0, 0], [0, 0, 3, 0], [0, 0, 0, 4]])
    data["test_decisions"]["requested section"] = 4
    with pytest.raises(ValueError):
        assess_fold(data)


def test_separate_folds_are_never_summed_or_treated_as_human_judgments():
    one = fold([[1, 0, 0, 0], [0, 2, 0, 0], [0, 0, 3, 0], [0, 0, 0, 4]])
    report = assess_report({"folds": {"dev-crossfit": one, "dev-forward": deepcopy(one)}})
    assert report["folds_are_separate"]
    assert "total" not in report
    assert "No overall" in markdown(report)


def test_no_common_grants_does_not_invent_a_section_comparison():
    result = assess_fold(fold([[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 5]]))
    assert result["priority_3_requested_section_intentions"]["common_granted_cohort"] == 0
    assert result["priority_3_requested_section_intentions"]["model_requested_predictions"] == 0
    assert result["overall_quality_verdict"] == "not_established"

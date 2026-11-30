import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import classification_report
from sklearn.tree import DecisionTreeClassifier

from audit_category_performance import leaf_paths
from category_evaluation import LABELS, category_metrics, majority_reference


def test_majority_reference_is_chosen_from_training_not_evaluation():
    reference = majority_reference(['another section'] * 3 + ['requested section'],
                                   ['requested section'] * 9 + ['another section'])
    assert reference['category'] == 'another section'
    assert reference['evaluation']['correct'] == 1
    assert reference['evaluation']['per_category']['requested section']['recall'] == 0


def test_category_scores_match_sklearn_with_missing_predictions():
    actual = list(LABELS) * 2
    predicted = ['requested section'] * 5 + ['another section', 'new section', 'new section']
    result = category_metrics(actual, predicted)
    independent = classification_report(actual, predicted, labels=list(LABELS), output_dict=True, zero_division=0)
    for label in LABELS:
        assert result['per_category'][label]['precision'] == pytest.approx(independent[label]['precision'])
        assert result['per_category'][label]['recall'] == pytest.approx(independent[label]['recall'])
        assert result['per_category'][label]['f1'] == pytest.approx(independent[label]['f1-score'])
    assert result['per_category']['rejected']['predicted'] == 0


def test_alignment_and_unsupported_labels_cannot_silently_change_scores():
    with pytest.raises(ValueError, match='ordered'):
        category_metrics(pd.Series(['rejected'], index=['a']), pd.Series(['rejected'], index=['b']))
    with pytest.raises(ValueError, match='Unexpected'):
        category_metrics(['approved'], ['requested section'])
    with pytest.raises(ValueError):
        majority_reference([], ['rejected'])


def test_reported_leaf_paths_reproduce_real_routes_including_missing_values():
    x = pd.DataFrame({'a': [0., 1., 2., 3., 4., 5., np.nan, np.nan],
                      'b': [0., 1., 0., 1., 0., 1., 0., 1.]})
    y = ['requested section'] * 3 + ['another section'] * 3 + ['new section'] * 2
    tree = DecisionTreeClassifier(max_depth=3, random_state=0).fit(x, y)
    paths = leaf_paths(tree, x.columns)
    for i, leaf in enumerate(tree.apply(x)):
        for condition in paths[leaf]:
            value = x.iloc[i][condition['feature']]
            follows = condition['missing_follows_this_branch'] if pd.isna(value) else (
                value <= condition['threshold'] if condition['operator'] == '<=' else value > condition['threshold'])
            assert follows

"""Category agreement and a training-selected reference; no allocation changes."""

import _paths  # Resolve the independent system without moving its files.
from collections import Counter

import numpy as np
import pandas as pd

from tune_trees import LABELS, metrics

REQUEST_TIME_CONFIRMATION = ('Karen confirmed with staff that the supplied data is available '
                             'at request time (30 November 2026).')


def category_metrics(actual, predicted):
    if isinstance(actual, pd.Series) and isinstance(predicted, pd.Series):
        if not actual.index.equals(predicted.index):
            raise ValueError('Category metrics require the same ordered requests')
    if np.asarray(actual).ndim != 1 or np.asarray(predicted).ndim != 1:
        raise ValueError('Category metrics require one-dimensional labels')
    result = metrics(actual, predicted)
    matrix = np.asarray(result['confusion_matrix'])
    result['labels'] = list(LABELS)
    result['per_category'] = {}
    for i, label in enumerate(LABELS):
        correct = int(matrix[i, i])
        support, proposed = int(matrix[i].sum()), int(matrix[:, i].sum())
        result['per_category'][label] = dict(
            actual=support, predicted=proposed, correct=correct,
            precision=correct / proposed if proposed else 0.,
            recall=correct / support if support else 0.,
            f1=2 * correct / (support + proposed) if support + proposed else 0.)
    return result


def majority_reference(training_labels, actual):
    training_labels = list(training_labels)
    if not training_labels or set(training_labels) - set(LABELS):
        raise ValueError('Reference requires nonempty approved training labels')
    counts = Counter(training_labels)
    # Tie order is fixed in advance, never chosen from evaluation outcomes.
    label = max(LABELS, key=lambda c: counts[c])
    return dict(
        role='Category prediction reference only; no section allocation or approval.',
        selection='Most frequent training label; no evaluation-based selection.',
        category=label, training_counts={c: counts[c] for c in LABELS},
        evaluation=category_metrics(actual, [label] * len(actual)))

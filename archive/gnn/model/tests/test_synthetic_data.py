"""Synthetic augmentation boundaries: no real data required."""

import pandas as pd
import pytest

from src import config
from src.data import Labelled, load_synthetic_training, training_data
from src.synthetic import graph_stats


def test_synthetic_files_are_tagged_and_consistent():
    syn = load_synthetic_training()
    assert len(syn.requests) == 3200
    assert len(syn.options) == 12800
    assert syn.requests.data_source.eq("synthetic").all()
    assert syn.options.data_source.eq("synthetic").all()
    assert syn.requests.request_id.str.startswith("SYN-").all()
    assert syn.options.request_id.str.startswith("SYN-").all()


def test_synthetic_never_enters_locked_test():
    empty = Labelled(
        options=pd.DataFrame(columns=["term_code"]),
        requests=pd.DataFrame(columns=["term_code"]),
    )
    with pytest.raises(ValueError, match="locked test"):
        training_data(empty, [config.TEST_TERM], include_synthetic=True)


def test_synthetic_is_added_only_when_requested():
    real = Labelled(
        options=pd.DataFrame(
            {
                "term_code": [config.DEV_TERMS[0]],
                "request_id": ["REAL-R1"],
                "data_source": ["real"],
            }
        ),
        requests=pd.DataFrame(
            {
                "term_code": [config.DEV_TERMS[0]],
                "request_id": ["REAL-R1"],
                "data_source": ["real"],
            }
        ),
    )
    plain = training_data(real, [config.DEV_TERMS[0]], include_synthetic=False)
    augmented = training_data(real, [config.DEV_TERMS[0]], include_synthetic=True)
    assert len(plain.requests) == 1
    assert len(augmented.requests) == 3201
    assert set(augmented.requests.data_source) == {"real", "synthetic"}


def test_synthetic_validation_is_separate():
    val = load_synthetic_training("validation")
    assert len(val.requests) == 300
    assert len(val.options) == 1200
    assert val.requests.synthetic_split.eq("validation").all()
    assert val.options.synthetic_split.eq("validation").all()


def test_synthetic_graph_has_shared_structure():
    syn = load_synthetic_training("train")
    stats = graph_stats(syn.options, syn.requests)
    assert stats["students"] == 300
    assert stats["courses"] >= 10
    assert stats["sections"] >= 60
    assert stats["mean_requests_per_student"] >= 3.5
    assert stats["mean_requests_per_section"] >= 5
    assert stats["min_requests_per_section"] >= 1


def test_validation_students_do_not_overlap_synthetic_train():
    train = load_synthetic_training("train")
    val = load_synthetic_training("validation")
    assert set(train.requests.student).isdisjoint(set(val.requests.student))
    assert set(train.requests.request_id).isdisjoint(set(val.requests.request_id))

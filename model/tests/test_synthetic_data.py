"""Synthetic augmentation boundaries: no real data required."""

import pandas as pd
import pytest

from src import config
from src.data import Labelled, load_synthetic_training, training_data


def test_synthetic_files_are_tagged_and_consistent():
    syn = load_synthetic_training()
    assert len(syn.requests) == 240
    assert len(syn.options) == 960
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
    assert len(augmented.requests) == 241
    assert set(augmented.requests.data_source) == {"real", "synthetic"}


def test_synthetic_validation_is_separate():
    val = load_synthetic_training("validation")
    assert len(val.requests) == 60
    assert len(val.options) == 240
    assert val.requests.synthetic_split.eq("validation").all()
    assert val.options.synthetic_split.eq("validation").all()

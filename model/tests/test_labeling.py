"""Checklist labelling helpers, on fabricated values (no student data)."""

import numpy as np
import pandas as pd

from labeling.checklist import _bit, _codes, _true


def test_unknown_stays_blank_never_zero():
    out = _bit([True, False, True], known=[True, True, False])
    assert out.iloc[0] == 1.0 and out.iloc[1] == 0.0 and np.isnan(out.iloc[2])


def test_yes_no_values_from_csv_and_frames_read_the_same():
    s = pd.Series(["True", "False", "1", "0", "1.0", "", None, True])
    assert _true(s).tolist() == [True, False, True, False, True, False, False, True]


def test_prerequisite_course_codes_are_read_from_catalogue_text():
    text = "EECE 330 AND (MATH 218 OR MATH 219) AND (STAT 230 OR STAT 233); EECE 310L"
    assert _codes(text) == ["EECE 330", "MATH 218", "MATH 219", "STAT 230", "STAT 233", "EECE 310L"]
    assert _codes(None) == [] and _codes(float("nan")) == []

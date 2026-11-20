"""Catalogue direction, source availability and isolation from outcomes/degree claims."""

import numpy as np
import pandas as pd
import pytest

from capsis_model.catalogue_context import AVAILABILITY, DEPENDENCY, catalogue_context
from capsis_model.checklist_inputs import active_columns


@pytest.fixture
def sources():
    rules = pd.DataFrame(
        {
            "course": ["EECE 230", "EECE 330", "EECE 340", "EECE 350", "EECE 360"],
            "prerequisites": ["", "EECE 230", "(EECE 330 OR EECE 350)", "", "EECE 230"],
        }
    ).set_index("course")
    programs = pd.DataFrame(
        {
            "major": ["CCE", "CCE", "ECE"],
            "course": ["EECE 340", "EECE 360", "EECE 340"],
            "role": ["required", "focus_area", "required"],
        }
    )
    return rules, programs


def table(courses, *, term=202610, major="CCE"):
    return pd.DataFrame({"term_code": term, "major": major, "course": courses})


def test_reference_is_to_later_required_course_not_own_prerequisite_count(sources):
    result = catalogue_context(table(["EECE 230", "EECE 330", "EECE 350", "EECE 340"]), *sources)
    assert result[DEPENDENCY].tolist() == [0, 1, 1, 0]
    # EECE 350 is an OR alternative: positive means listed, not mandatory individual need.
    assert result[AVAILABILITY].tolist() == [1, 1, 1, 1]


@pytest.mark.parametrize(
    "term,major,course",
    [(202520, "CCE", "EECE 330"), (202610, "OTHER", "EECE 330"), (202620, "CCE", "EECE 798X")],
)
def test_unavailable_edition_major_or_course_is_unknown_not_false(sources, term, major, course):
    result = catalogue_context(table([course], term=term, major=major), *sources)
    assert result[DEPENDENCY].isna().all()
    assert result[AVAILABILITY].eq(0).all()


def test_lookup_does_not_use_outcome_or_student_specific_claims(sources):
    a = table(["EECE 330"]).assign(decision="requested section", graduating_this_term=1)
    b = a.assign(decision="rejected", graduating_this_term=0)
    assert catalogue_context(a, *sources)[DEPENDENCY].equals(
        catalogue_context(b, *sources)[DEPENDENCY]
    )


def test_protected_term_and_duplicate_request_ids_are_rejected(sources):
    with pytest.raises(ValueError, match="development"):
        catalogue_context(table(["EECE 330"], term=202710), *sources)
    a = table(["EECE 330", "EECE 350"])
    a.index = ["same", "same"]
    with pytest.raises(ValueError, match="unique"):
        catalogue_context(a, *sources)


def test_feature_availability_is_selected_in_training_only_and_targets_are_blocked():
    train = table(["EECE 330", "EECE 350"]).assign(**{DEPENDENCY: np.nan, AVAILABILITY: 0.0})
    val = train.assign(**{DEPENDENCY: [0.0, 1.0], AVAILABILITY: 1.0})
    assert active_columns(train, ["major"], True, [DEPENDENCY]) == ["major"]
    assert active_columns(train, ["major"], True, [AVAILABILITY]) == ["major"]
    assert active_columns(val, ["major"], True, [DEPENDENCY]) == ["major", DEPENDENCY]
    with pytest.raises(ValueError, match="forbidden"):
        active_columns(train, ["major"], True, ["decision"])

"""The next-feature worklist must not expose prior labels or alter request context."""

import pytest

from input_review.prepare_feature37_review import CONTEXT, FEATURE, build_review_rows


def context():
    row = dict.fromkeys(CONTEXT, "")
    row.update(request_id="00001", student="S-0007", term_code="202610", course="EECE 331",
               recorded_major="CCE", recorded_class_level="4.0",
               original_student_note_ids="C000075", source_index_ids="C000075;C000212",
               original_student_note_count="1", linked_source_cell_count="2")
    return row


def test_blank_form_preserves_identity_and_discards_prior_outcomes_and_answers():
    source = dict(context(), decision="rejected", binary_graduation_need_policy="1",
                  course_needed_to_graduate_on_time="0", reviewer_id="Earlier reviewer",
                  **{FEATURE: "1"})
    result = build_review_rows([source])[0]
    assert {key: result[key] for key in CONTEXT} == context()
    assert result[FEATURE] == result["reviewer_id"] == ""
    assert result["review_status"] == "pending"
    assert "decision" not in result
    assert "binary_graduation_need_policy" not in result
    assert "course_needed_to_graduate_on_time" not in result
    assert source[FEATURE] == "1"


def test_no_source_lead_does_not_become_a_no_label():
    row = context()
    row.update(original_student_note_ids="", source_index_ids="",
               original_student_note_count="0", linked_source_cell_count="0")
    assert build_review_rows([row])[0][FEATURE] == ""


def test_duplicate_requests_and_protected_terms_fail():
    with pytest.raises(ValueError, match="Duplicate"):
        build_review_rows([context(), context()])
    row = context()
    row["term_code"] = "202710"
    with pytest.raises(ValueError, match="protected"):
        build_review_rows([row])


def test_review_cannot_invent_missing_source_identity():
    row = context()
    del row["student"]
    with pytest.raises(ValueError, match="incomplete"):
        build_review_rows([row])

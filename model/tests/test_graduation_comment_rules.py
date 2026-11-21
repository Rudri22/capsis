"""Prevent unsupported graduation labels from lexical matches or copied claims."""

import pytest

from capsis_model.graduation_comment_rules import (
    assess_comment,
    assess_source_comment,
    combine_claims,
)


@pytest.mark.parametrize("text", [
    "I need this course in order to graduate.",
    "I need to take EECE 442 to be able to graduate spring Spring 2025-2026.",
    "It is my last semester and I have to take this course.",
    "I might graduate late if I don't take it in the upcoming fall.",
    "I cannot graduate without this course.",
])
def test_explicit_request_linked_graduation_declarations(text):
    assert assess_comment(text, "EECE 442")[0] == "1"


@pytest.mark.parametrize("text", [
    "I do not need this course to graduate.",
    "This course is not required for my graduation.",
    "I can graduate on time without this course.",
])
def test_explicit_no_does_not_match_embedded_positive_words(text):
    assert assess_comment(text, "EECE 442")[0] == "0"


@pytest.mark.parametrize("text", [
    "", "Approved", "Rejected", "E4", "This is a required course",
    "The class is available only for graduates. There are 18 places out of 25.",
    "I need this course for graduate studies.",
    "I am not graduating this semester.",
    "I am graduating next year.",
    "I am late and I need to graduate on time please! Check my transcript.",
    "If I were graduating I would need this course to graduate.",
    "I need EECE 331 to graduate.",
    "I need EECE 442 and EECE 331 to graduate.",
    "I don't really need this course to graduate.",
])
def test_absence_restrictions_negation_other_courses_and_hypotheticals_stay_unknown(text):
    assert assess_comment(text, "EECE 442")[0] == ""


def test_conflicting_claims_do_not_become_an_agreed_label():
    assert combine_claims(["1", "0"])[0] == ""
    assert assess_comment(
        "I need this course to graduate. I can graduate on time without this course.",
        "EECE 442",
    )[0] == ""


@pytest.mark.parametrize("kind", [
    "staff_column_candidate_authorship_unverified",
    "threaded_excel_comment",
    "native_excel_note",
    "text_matches_student_note",
])
def test_linkage_does_not_make_an_annotation_a_student_declaration(kind):
    row = {"source_kind": kind, "source_text": "I need this course to graduate."}
    assert assess_source_comment(row, "EECE 442") == (
        "", "source_authorship_unverified_manual_review"
    )
    assert assess_source_comment(dict(row, source_kind="student_master_notes"), "EECE 442")[0] == "1"


def test_duplicate_cells_and_empty_sources_do_not_invent_negative_claims():
    assert combine_claims(["1", "1", ""])[0] == "1"
    assert combine_claims([])[0] == ""
    assert combine_claims(["", ""])[0] == ""


def test_last_fall_statement_is_a_need_declaration_for_its_named_course_only():
    text = "It is my last fall and 332 is only given in fall so I should take it."
    assert assess_comment(text, "EECE 332")[0] == "1"
    assert assess_comment(text, "EECE 442")[0] == ""
    assert assess_comment(f"{text} I also requested EECE 442.", "EECE 332")[0] == ""


def test_concentration_completion_in_time_does_not_automatically_mean_graduation():
    assert assess_comment(
        "Need to take it for my concentration software area to finish in time", "EECE 430"
    )[0] == ""

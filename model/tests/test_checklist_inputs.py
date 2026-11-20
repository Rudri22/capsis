"""Checklist evidence, ambiguous claims and prediction-time leakage checks."""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from capsis_model.checklist_inputs import (
    CHECKLIST_FIELDS,
    EXTRA_FIELDS,
    active_columns,
    attach_master_claims,
    evidence_template,
    merge_verified_evidence,
    note_claims,
)


@pytest.fixture
def requests():
    return pd.DataFrame(
        [
            dict(
                request_id="r1",
                term_code=202610,
                student="S-demo",
                course="EECE 330",
                major="CCE",
                form="courses",
                start_time="2025-05-01T09:00:00Z",
                completion_time="2025-05-01T09:05:00Z",
            )
        ]
    ).set_index("request_id")


def record(requests, **changes):
    r = evidence_template(requests).iloc[[0]].copy()
    values = dict(
        value="1",
        source_kind="staff_record",
        source_reference="archived/transcript",
        source_as_of="2025-04-30T10:00:00Z",
        available_at="2025-04-30T10:00:00Z",
        prediction_cutoff="2025-05-02T10:00:00Z",
        cutoff_reference="dated/form-close",
        verified_by="staff-reviewer",
    )
    for key, value in (values | changes).items():
        r[key] = value
    return r


def test_blank_template_does_not_impute_false_facts(requests):
    template = evidence_template(requests)
    assert len(template) == len(CHECKLIST_FIELDS)
    result, audit = merge_verified_evidence(requests, template)
    assert result[list(CHECKLIST_FIELDS)].isna().all().all()
    assert audit["accepted_records"] == 0


def test_accepts_only_identity_matched_predecision_evidence(requests):
    values, _ = merge_verified_evidence(requests, record(requests))
    assert values.loc["r1", "graduating_this_term"] == 1
    assert pd.isna(values.loc["r1", "eligibility_verified"])


@pytest.mark.parametrize(
    "changes,match",
    [
        ({"source_kind": "final_schedule"}, "archived"),
        ({"source_kind": "student_form"}, "archived"),
        ({"available_at": "2025-05-03T10:00:00Z"}, "cutoff"),
        ({"source_as_of": "2025-05-03T10:00:00Z"}, "cutoff"),
        ({"available_at": "2025-05-01 10:00:00"}, "timezone"),
        ({"student": "S-wrong"}, "identity"),
        ({"verified_by": ""}, "references"),
        ({"feature": "reason_graduation"}, "forbidden"),
        ({"feature": "request_approved"}, "forbidden"),
        ({"value": "nan"}, "finite"),
        ({"value": "2"}, "binary"),
    ],
)
def test_blocks_leakage_and_invalid_checklist_records(requests, changes, match):
    with pytest.raises(ValueError, match=match):
        merge_verified_evidence(requests, record(requests, **changes))


def test_course_budget_must_be_whole_and_nonnegative(requests):
    for value in ["-1", "0.5"]:
        with pytest.raises(ValueError, match="whole-seat"):
            merge_verified_evidence(
                requests, record(requests, feature="course_budget_remaining", value=value)
            )
    values, _ = merge_verified_evidence(
        requests, record(requests, feature="course_budget_remaining", value="0")
    )
    assert values.loc["r1", "course_budget_remaining"] == 0


def test_ambiguous_or_unmentioned_claims_stay_unknown():
    for text in [
        "Undergraduate",
        "This class is restricted to graduate students",
        "Please help with capacity",
        "I need to graduate on time",
    ]:
        assert all(pd.isna(v) for v in note_claims(text, 202610).values())
    assert (
        note_claims("I am graduating this semester", 202610)["reported_graduating_this_term"] == 1
    )
    assert (
        note_claims("I am not graduating this semester", 202610)["reported_graduating_this_term"]
        == 0
    )
    assert (
        note_claims("I need EECE 442 to be able to graduate spring Spring 2025-2026", 202610)[
            "reported_graduating_this_term"
        ]
        == 0
    )
    claims = note_claims("I need this course in order to graduate", 202610)
    assert claims["reported_course_required_for_graduation"] == 1
    assert pd.isna(claims["reported_graduating_this_term"])
    assert note_claims("I would like to repeat it", 202610)["reported_repeat_request"] == 1


def test_extra_column_selection_uses_training_partition_only(requests):
    train = requests.copy()
    for col in EXTRA_FIELDS:
        train[col] = np.nan
    assert active_columns(train, ["major"], True) == ["major"]
    valid = train.copy()
    valid["graduating_this_term"] = 1
    assert active_columns(train, ["major"], True) == ["major"]


def make_master(path, *, duplicate=False, modified=None):
    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "22.5.25"
    sheet.append(
        ["ID number", "Course no.", "Start time", "Completion time", "Notes", "Last modified time"]
    )
    row = [
        "private-id",
        "EECE 330",
        datetime(2025, 5, 1, 9),
        datetime(2025, 5, 1, 9, 5),
        "I am graduating this semester",
        modified,
    ]
    sheet.append(row)
    if duplicate:
        sheet.append(row)
    staff = workbook.create_sheet("staff")
    staff.append(["Notes", "decision"])
    staff.append(["I am not graduating this semester", "rejected"])
    workbook.save(path)


def test_extracts_only_master_answers_without_staff_tab_backfill(requests, tmp_path):
    name = tmp_path / "Fall 2025-2026 registration - EECE courses_test(1-465).xlsx"
    make_master(name)
    result, audit, links = attach_master_claims(requests, requests.reset_index(), tmp_path)
    assert result.loc["r1", "reported_graduating_this_term"] == 1
    assert audit["linked_nonempty_master_notes"] == 1 and len(links) == 1
    assert all("2026-2027" not in p for p in audit["source_hashes"])


@pytest.mark.parametrize("duplicate,modified", [(True, None), (False, datetime(2025, 5, 2, 9))])
def test_ambiguous_or_later_modified_master_answers_are_not_inputs(
    requests, tmp_path, duplicate, modified
):
    path = tmp_path / "Fall 2025-2026 registration - EECE courses_test(1-465).xlsx"
    make_master(path, duplicate=duplicate, modified=modified)
    result, audit, _ = attach_master_claims(requests, requests.reset_index(), tmp_path)
    assert pd.isna(result.loc["r1", "reported_graduating_this_term"])
    assert audit["linked_nonempty_master_notes"] == 0

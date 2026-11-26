"""Audit outputs keep uncertain observations separate from verified facts."""

import hashlib
import json

import pandas as pd
import pytest

from capsis_model.data_audit import SOURCES, build_audit, run_audit


@pytest.fixture
def tables():
    result = {
        "requests": pd.DataFrame(
            [
                dict(
                    request_id="r1",
                    term_code="1",
                    student="private-student",
                    course="X",
                    cross_listed_as="",
                    has_petition="True",
                ),
                dict(
                    request_id="r2",
                    term_code="1",
                    student="private-student",
                    course="X",
                    cross_listed_as="",
                    has_petition="False",
                ),
            ]
        ),
        "decisions": pd.DataFrame(
            [
                dict(
                    request_id="r1",
                    outcome="already_registered",
                    label_source="staff_note",
                    label_confidence="high",
                ),
                dict(
                    request_id="r2",
                    outcome="not_placed",
                    label_source="schedule",
                    label_confidence="low",
                ),
            ]
        ),
        "coverage": pd.DataFrame(
            [
                dict(
                    request_id=rid,
                    term_code="1",
                    student="private-student",
                    final_enrollment_rows="1",
                    retained_candidate_rows="0",
                )
                for rid in ["r1", "r2"]
            ]
        ),
        "schedules": pd.DataFrame(columns=["term_code", "student", "crn", "course"]),
        "schedule_meetings": pd.DataFrame(
            columns=["term_code", "student", "crn", "course", "days", "start_minute", "end_minute"]
        ),
        "sections": pd.DataFrame(
            [dict(term_code="1", crn="10", course="X", capacity="10", room_capacity="")]
        ),
        "resis_sections": pd.DataFrame(
            [
                dict(
                    term_code="1",
                    crn="10",
                    course="X",
                    public_limit="12",
                    tightest_room_capacity="20",
                ),
                dict(
                    term_code="1",
                    crn="11",
                    course="X",
                    public_limit="12",
                    tightest_room_capacity="20",
                ),
            ]
        ),
        "meetings": pd.DataFrame(
            [dict(term_code="1", crn="10", days="M", start_minute="600", end_minute="650")]
        ),
        "resis_meetings": pd.DataFrame(
            [dict(term_code="1", crn="10", days="M", start_24="10:00", end_24="10:50")]
        ),
        "options": pd.DataFrame(
            [
                dict(
                    request_id=rid,
                    term_code="1",
                    student="private-student",
                    course="X",
                    candidate_crn="10",
                    is_new_section_option="False",
                    clash_minutes="0",
                )
                for rid in ["r1", "r2"]
            ]
        ),
    }
    for name in ("schedules", "schedule_meetings"):
        result[name]["schedule_provenance"] = "partial_reconstruction_from_final"
    return result


def test_unknown_holdings_approvals_and_budgets_are_not_invented(tables):
    frames, summary = build_audit(tables)
    requests = frames["request_evidence"]
    assert requests.department_outcome.tolist() == ["already_registered", "not_placed"]
    assert requests.access_effect.tolist() == [
        "staff_reports_existing_access",
        "unknown_at_request_time",
    ]
    assert requests.approved_exception_at_request_time.eq("unknown").all()
    assert requests.schedule_is_empty_verified.eq(False).all()
    assert requests.requests_in_student_course_group.tolist() == [2, 2]
    assert summary["petition_submitted_without_approval_evidence"] == 1
    assert summary["raw_zero_clashes_now_unknown"] == 2
    assert summary["candidates_certified_by_this_audit"] == 0


def test_section_union_includes_no_candidate_sections_and_exposes_conflicting_limits(tables):
    frames, summary = build_audit(tables)
    assert set(frames["section_inventory"].crn) == {"10", "11"}
    assert summary["sections_only_in_resis"] == 1
    assert summary["public_limit_conflicts"] == 1
    assert frames["section_inventory"].authorized_course_extra_seat_budget.eq("unknown").all()
    assert frames["section_inventory"].historical_extra_seats_are_authorization.eq(False).all()


def test_summary_does_not_publish_private_identifiers_and_sources_are_preserved(tables):
    before = {name: frame.copy(deep=True) for name, frame in tables.items()}
    _, summary = build_audit(tables)
    assert "private-student" not in json.dumps(summary)
    assert "r1" not in json.dumps(summary)
    for name in tables:
        pd.testing.assert_frame_equal(before[name], tables[name])


def test_duplicate_request_ids_stop_the_audit_instead_of_choosing_a_label(tables):
    tables["decisions"] = pd.concat(
        [tables["decisions"], tables["decisions"].iloc[:1]], ignore_index=True
    )
    with pytest.raises(ValueError, match="unique"):
        build_audit(tables)


def test_mismatched_request_identity_cannot_be_joined_silently(tables):
    tables["coverage"].loc[0, "student"] = "other"
    with pytest.raises(ValueError, match="student disagrees"):
        build_audit(tables)


def test_run_records_source_and_output_hashes_and_refuses_overwrite(tables, tmp_path):
    roots = {name: tmp_path / name for name in SOURCES}
    for group, files in SOURCES.items():
        roots[group].mkdir()
        for name, filename in files.items():
            tables[name].to_csv(roots[group] / filename, index=False)
    out = tmp_path / "audit"
    run_audit(**roots, out=out)
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["source_sha256_before"] == manifest["source_sha256_after"]
    assert (
        manifest["output_sha256"]["request_evidence.csv"]
        == hashlib.sha256((out / "request_evidence.csv").read_bytes()).hexdigest()
    )
    with pytest.raises(ValueError, match="fresh"):
        run_audit(**roots, out=out)

"""Missing observations cannot establish empty schedules or clash-free options."""

import numpy as np
import pandas as pd
import pytest
from test_schedules import clash_tables, copies, options

from capsis_model.schedules import (
    load_known_students,
    merge_section_meetings,
    request_time_clashes,
    schedule_features,
    timed_meetings,
)


def test_an_emptied_reconstruction_is_not_a_verified_empty_schedule(tmp_path):
    pd.DataFrame(
        [
            dict(
                request_id="r2",
                term_code=1,
                student="b",
                final_enrollment_rows=1,
                retained_candidate_rows=0,
                request_time_verified=False,
                schedule_complete=False,
                as_of="",
                request_submitted_at="2026-01-01T10:00:00Z",
            )
        ]
    ).to_csv(tmp_path / "request_schedule_coverage.csv", index=False)
    known = load_known_students(tmp_path)
    assert ("1", "b") not in known
    assert (
        schedule_features(options(), copies(), known_students=known)
        .student_registered_sections.iloc[2:]
        .isna()
        .all()
    )


def test_only_complete_verified_empty_snapshots_before_each_request_count_as_empty(tmp_path):
    rows = []
    for student, verified, complete, asof in [
        ("valid", True, True, "2026-01-01T09:00:00Z"),
        ("late", True, True, "2026-01-01T11:00:00Z"),
        ("partial", True, False, "2026-01-01T09:00:00Z"),
        ("undated", True, True, ""),
    ]:
        rows.append(
            dict(
                request_id=student,
                term_code=1,
                student=student,
                retained_candidate_rows=0,
                request_time_verified=verified,
                schedule_complete=complete,
                as_of=asof,
                request_submitted_at="2026-01-01T10:00:00Z",
            )
        )
    # Different requests by one student must not share unsupported empty-state evidence.
    rows += [
        dict(rows[0], request_id="mixed-a", student="mixed"),
        dict(rows[0], request_id="mixed-b", student="mixed", schedule_complete=False),
    ]
    pd.DataFrame(rows).to_csv(tmp_path / "request_schedule_coverage.csv", index=False)
    assert load_known_students(tmp_path) == {("valid", "1", "valid"), ("mixed-a", "1", "mixed")}


@pytest.mark.parametrize(
    "change",
    [
        "missing_candidate",
        "bad_candidate",
        "missing_held",
        "bad_held",
        "invalid_day",
        "inverted_time",
    ],
)
def test_missing_any_mandatory_meeting_keeps_clash_unknown(change):
    opts, _, req, sched, held, sections = clash_tables()
    if change == "missing_candidate":
        sections = sections[sections.crn.ne("101")]
    elif change == "bad_candidate":
        sections = pd.concat(
            [
                sections,
                pd.DataFrame(
                    [
                        dict(
                            term_code="202520",
                            crn="101",
                            days="M",
                            start_minute=np.nan,
                            end_minute=700,
                        )
                    ]
                ),
            ],
            ignore_index=True,
        )
    elif change == "missing_held":
        held = held[held.crn.ne("900")]
    elif change == "bad_held":
        held = pd.concat(
            [
                held,
                pd.DataFrame(
                    [
                        dict(
                            term_code="202520",
                            student="S1",
                            crn="900",
                            course="PHYS 210",
                            days="M",
                            start_minute=np.nan,
                            end_minute=700,
                        )
                    ]
                ),
            ],
            ignore_index=True,
        )
    elif change == "invalid_day":
        sections.loc[sections.crn.eq("101"), "days"] = "TBA"
    else:
        sections.loc[sections.crn.eq("101"), "end_minute"] = 550
    clash = request_time_clashes(opts, req, sched, held, sections)
    assert np.isnan(clash.iloc[0])


def test_optional_async_evidence_requires_explicit_verification():
    opts, _, req, sched, held, sections = clash_tables()
    sections.loc[sections.crn.eq("101"), ["days", "start_minute", "end_minute"]] = [
        "",
        np.nan,
        np.nan,
    ]
    sections["meeting_mode"] = "asynchronous"
    sections["meeting_mode_verified"] = False
    assert np.isnan(request_time_clashes(opts, req, sched, held, sections).iloc[0])
    sections.loc[sections.crn.eq("101"), "meeting_mode_verified"] = True
    assert request_time_clashes(opts, req, sched, held, sections).iloc[0] == 0


def test_extra_meeting_rows_without_registration_rows_cannot_prove_a_complete_timetable():
    opts, _, req, sched, held, sections = clash_tables()
    held = pd.concat(
        [
            held,
            pd.DataFrame(
                [
                    dict(
                        term_code="202520",
                        student="S1",
                        crn="999",
                        course="OTHER",
                        days="T",
                        start_minute=600,
                        end_minute=700,
                    )
                ]
            ),
        ],
        ignore_index=True,
    )
    assert np.isnan(request_time_clashes(opts, req, sched, held, sections).iloc[0])


def test_resis_adds_mandatory_meetings_and_preserves_unknown_components():
    clean = pd.DataFrame(
        [dict(term_code="1", crn="10", days="M", start_minute=600, end_minute=650)]
    )
    resis = pd.DataFrame(
        [
            dict(term_code="1", crn="10", days="M", start_24="10:00", end_24="10:50"),
            dict(term_code="1", crn="10", days="T", start_24="11:00", end_24="11:50"),
        ]
    )
    assert len(timed_meetings(merge_section_meetings(clean, resis))) == 2
    resis.loc[1, "start_24"] = ""
    assert timed_meetings(merge_section_meetings(clean, resis)) is None


def test_disagreeing_timetable_exports_are_not_resolved_by_picking_one():
    clean = pd.DataFrame(
        [dict(term_code="1", crn="10", days="M", start_minute=600, end_minute=650)]
    )
    resis = pd.DataFrame(
        [dict(term_code="1", crn="10", days="M", start_24="11:00", end_24="11:50")]
    )
    merged = merge_section_meetings(clean, resis)
    assert merged.meeting_evidence_issue.eq("conflicting_meeting_exports").all()
    assert timed_meetings(merged) is None


def test_combined_and_separate_weekday_rows_are_equivalent():
    clean = pd.DataFrame(
        [dict(term_code="1", crn="10", days="MWF", start_minute=600, end_minute=650)]
    )
    resis = pd.DataFrame(
        [dict(term_code="1", crn="10", days=day, start_24="10:00", end_24="10:50") for day in "MWF"]
    )
    merged = merge_section_meetings(clean, resis)
    assert merged.meeting_evidence_issue.eq("").all()
    assert timed_meetings(merged) == [(day, 600, 650) for day in "FMW"]


def test_a_held_courses_missing_lab_is_checked_from_the_section_inventory():
    opts, _, req, sched, held, sections = clash_tables()
    sections = pd.concat(
        [
            sections,
            pd.DataFrame(
                [
                    dict(term_code="202520", crn="900", days="F", start_minute=600, end_minute=650),
                    dict(term_code="202520", crn="900", days="M", start_minute=625, end_minute=675),
                ]
            ),
        ],
        ignore_index=True,
    )
    assert request_time_clashes(opts, req, sched, held, sections).iloc[0] == 50
    sections.loc[sections.crn.eq("900") & sections.days.eq("M"), "start_minute"] = np.nan
    assert np.isnan(request_time_clashes(opts, req, sched, held, sections).iloc[0])

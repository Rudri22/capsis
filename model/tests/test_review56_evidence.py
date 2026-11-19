"""Rudy's three reproduced PR #56 evidence gaps."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from test_data_audit import tables as tables  # noqa: F401

from capsis_model import metrics
from capsis_model.data_audit import build_audit
from capsis_model.optimizer import OptimizerConfig, solve
from capsis_model.schedules import load_known_students, request_time_clashes, schedule_features


def test_verified_empty_does_not_cover_an_unlisted_request_by_the_same_student(tmp_path):
    req = pd.DataFrame(
        [
            dict(
                request_id=r,
                term_code="1",
                student="s",
                course="X",
                start_time="2026-01-01T10:00:00Z",
            )
            for r in ["a", "b"]
        ]
    )
    coverage = pd.DataFrame(
        [
            dict(
                request_id="a",
                term_code="1",
                student="s",
                request_time_verified=True,
                schedule_complete=True,
                retained_candidate_rows=0,
                as_of="2026-01-01T09:00:00Z",
                request_submitted_at="2026-01-01T10:00:00Z",
            )
        ]
    )
    coverage.to_csv(tmp_path / "request_schedule_coverage.csv", index=False)
    known = load_known_students(tmp_path, req)
    options = req.assign(option_id="10")
    schedules = pd.DataFrame(columns=["term_code", "student", "crn", "course"])
    held = schedules.assign(
        days=pd.Series(dtype=str),
        start_minute=pd.Series(dtype=float),
        end_minute=pd.Series(dtype=float),
    )
    section = pd.DataFrame(
        [dict(term_code="1", crn="10", days="M", start_minute=600, end_minute=650)]
    )
    clashes = request_time_clashes(options, req, schedules, held, section, known)
    assert clashes.iloc[0] == 0 and np.isnan(clashes.iloc[1])
    counts = schedule_features(options, schedules, req, known).student_registered_sections
    assert counts.iloc[0] == 0 and np.isnan(counts.iloc[1])
    coverage["student"] = "wrong"
    coverage.to_csv(tmp_path / "request_schedule_coverage.csv", index=False)
    with pytest.raises(ValueError, match="identity"):
        load_known_students(tmp_path, req)


@pytest.mark.parametrize("source", ["schedules", "schedule_meetings"])
def test_audit_rejects_final_or_untagged_copies(tables, source):  # noqa: F811
    tables[source] = pd.DataFrame(
        [
            dict(
                term_code="1",
                student="private-student",
                crn="10",
                course="X",
                schedule_provenance="final",
            )
        ]
    )
    with pytest.raises(ValueError, match="request-time"):
        build_audit(tables)
    tables[source] = tables[source].drop(columns="schedule_provenance")
    with pytest.raises(ValueError, match="request-time"):
        build_audit(tables)


def test_unknown_timing_is_pending_and_never_counted_as_checked_resolution():
    frame = pd.DataFrame([dict(request_id="a", option_id="10", course="X", clash_minutes=np.nan)])
    cfg = OptimizerConfig(max_added_seats=0)
    assert solve(frame, np.array([0.9]), pd.Series({10: 1}), cfg).chosen.sum() == 0
    permissive = solve(
        frame, np.array([0.9]), pd.Series({10: 1}), replace(cfg, allow_unknown_timing=True)
    )
    assert permissive.chosen.sum() == 1
    assert permissive.allocation_evidence_status.iloc[0] == "pending_unknown_timing"
    audit = metrics.violations(permissive, pd.Series({10: 1}), 0)
    assert audit["V_time"] == 0 and audit["V_time_unchecked"] == 1
    pred = pd.Series({"a": "10"})
    assert metrics.resolution_rate(
        pred, audit["per_request"], audit["per_request_unchecked"]
    ).tolist() == [0]

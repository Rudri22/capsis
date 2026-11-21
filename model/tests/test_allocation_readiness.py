"""Readiness must preserve the full observed roster without claiming feasibility."""

import csv
import json

import pytest

from input_review.prepare_allocation_readiness import (
    SOURCE_FILES,
    development_rows,
    digest,
    prepare,
    summarize,
)


def request(key, student, evidence="partial_reconstruction_from_final"):
    return {"request_id": key, "term_code": "202620", "student": student,
            "course": "EECE 331", "schedule_evidence": evidence,
            "request_time_snapshot": "missing"}


def test_full_roster_includes_requests_outside_classifier_cohort():
    rows = [request("one", "s1"), request("two", "s2"),
            request("three", "s3", "no_final_schedule_available")]
    result = summarize(rows, rows[:1], [])
    term = result["202620"]
    assert term["recorded_request_rows"] == 3
    assert term["frozen_reference_requests"] == 1
    assert term["outside_frozen_reference"] == 2
    assert term["schedule_evidence"]["partial_reconstruction_from_final"] == 2
    assert term["schedule_evidence"]["no_final_schedule_available"] == 1
    assert term["status"] == "blocked_pending_verified_inputs"
    # No observed data for an earlier term does not become a verified empty intake.
    assert result["202520"]["status"] == "blocked_pending_verified_inputs"


def test_protected_rows_are_ignored_before_identity_and_evidence_use(tmp_path):
    path = tmp_path / "requests.csv"
    with path.open("w", newline="") as handle:
        fields = list(request("one", "s1"))
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow(request("one", "s1"))
        writer.writerow({"term_code": "202710"})
        writer.writerow({"term_code": "202720"})
    assert development_rows(path) == [request("one", "s1")]


def test_changed_identity_or_duplicate_cannot_silently_shrink_cohort():
    row = request("one", "s1")
    with pytest.raises(ValueError, match="identities differ"):
        summarize([row], [dict(row, student="s2")], [])
    with pytest.raises(ValueError, match="unique"):
        summarize([row, row], [row], [])


def test_changed_raw_source_requires_reconciliation_before_output(tmp_path):
    audit, study, data = [tmp_path / name for name in ("audit", "study", "data")]
    for directory in (audit, study, data):
        directory.mkdir()
    hashes = {}
    for name, relative in SOURCE_FILES.items():
        path = data / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original", encoding="utf-8")
        hashes[name] = digest(path)
    (audit / "manifest.json").write_text(json.dumps({
        "source_sha256_before": hashes, "source_sha256_after": hashes,
    }), encoding="utf-8")
    (study / "results.json").write_text("{}", encoding="utf-8")
    (study / "completed.json").write_text(json.dumps({
        "results_sha256": digest(study / "results.json"),
    }), encoding="utf-8")
    (study / "manifest.json").write_text("{}", encoding="utf-8")
    (data / "clean/requests.csv").write_text("changed", encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="sources changed"):
        prepare(audit, study, out, data)
    assert not out.exists()

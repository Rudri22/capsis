import hashlib
import json
import subprocess
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from workflow import demo_tree, pr70


def test_pr70_frozen_release_and_vendor_checksums():
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    assert artifact["source_revision"] == pr70.REVISION == demo_tree.ALLOCATOR_REVISION
    assert artifact["fitted_artifact_sha256"] == pr70.FITTED_SHA256
    assert len(artifact["input_columns"]) == 10
    vendor = Path(pr70.__file__).with_name("pr70_vendor")
    manifest = json.loads((vendor / "manifest.json").read_text())
    for name, expected in manifest.items():
        if name.endswith(".py"):
            source = (vendor / name).read_bytes().replace(b"\r\n", b"\n")
            assert hashlib.sha256(source).hexdigest() == expected


def test_pr70_pinned_optimizer_executes_in_isolation():
    request = {"request_id": "r1", "term_code": "202710", "prediction": "requested section",
               "requested_crn": "12345", "requested_crns": ["12345"], "any_section": False,
               "semester_type": "fall", "class_level": "E4", "technical_elective": None,
               "submitted_at": "2026-01-01T10:00:00Z"}
    option = {"request_id": "r1", "term_code": "202710", "crn": "12345",
              "section_resource": "section:12345", "room_resources": ["room:12345"],
              "hard_failure": False, "clash": False}
    payload = {"term": "202710", "requests": [request], "options": [option],
               "resources": {"section:12345": {"remaining": 1, "capacity": 20, "occupied": 19},
                             "room:12345": {"remaining": 1}}}
    process = subprocess.run(
        [sys.executable, str(Path(pr70.__file__).with_name("pr70_runner.py"))],
        input=json.dumps(payload), text=True, capture_output=True, check=True, timeout=30,
    )
    result = json.loads(process.stdout)
    assert [row["crn"] for row in result["proposals"]] == ["12345"]
    assert result["optimizer_diagnostics"]["placements"] == 1


@pytest.mark.django_db
def test_pr70_standing_guard_and_expansion_never_register_students(a_request, monkeypatch):
    from workflow import department_schedules
    from workflow.models import SeatHeadroom

    section = a_request.requested_section
    section.capacity = 18
    section.room_capacity = 22
    section.save()
    SeatHeadroom.objects.create(
        section=section, seats_left=4, enrolled=18, public_capacity=18,
        room_capacity=22, room="TEST 101", term_name=a_request.term.name,
        crn=section.crn, course_label=a_request.course.code, request_count=1,
        captured_on=date(2026, 1, 1), source_digest="a" * 64,
    )
    monkeypatch.setattr(pr70, "table", lambda name, field: {
        a_request.course.code: 4 if field == "standing_floor" else 2,
    })
    monkeypatch.setattr(demo_tree, "review_records", lambda term: {})
    monkeypatch.setattr(demo_tree, "results", lambda term: {})
    monkeypatch.setattr(demo_tree, "explain", lambda features, artifact: ("requested section", []))
    monkeypatch.setattr(department_schedules, "review_schedule", lambda student, term: (
        [], None, None, False,
    ))
    captured = {}

    def run(args, **kwargs):
        captured.update(json.loads(kwargs["input"]))
        return SimpleNamespace(stdout=json.dumps({
            "proposals": [], "staff_review": {str(a_request.pk): "Standing needs review"},
        }))

    monkeypatch.setattr(pr70.subprocess, "run", run)
    entry = {"student": a_request.student.pseudonym, "course": a_request.course.code,
             "features": {"class_level": a_request.student.class_level}}
    result = pr70.build(a_request.term, {"source1": a_request},
                        {"input_columns": ["class_level"]}, {"requests": {"source1": entry}})
    assert captured["requests"][0]["prediction"] == "rejected"
    assert result["capacity_plan"][section.crn]["suggested_extra_seats"] == 1
    assert result["allocations"][str(a_request.pk)]["review"] == "Standing needs review"
    assert result["tree_predictions"][str(a_request.pk)] == "requested section"
    a_request.refresh_from_db()
    assert a_request.granted_section_id is None
    assert not a_request.student.current_sections.exists()

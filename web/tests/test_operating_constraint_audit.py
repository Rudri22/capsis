"""An interrupted evidence-loss audit must never leave room limits unconfirmed."""

import hashlib
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import Request
from tests.test_physical_capacity import crosslisted
from workflow import demo_tree, pr70, services
from workflow.physical_capacity import ledger
from workflow.setup_models import StudentSubmission


@pytest.mark.django_db
@pytest.mark.parametrize("fail_during_fault", [False, True])
def test_room_audit_rolls_back_after_success_or_failure(
    a_request, monkeypatch, tmp_path, settings, fail_during_fault,
):
    settings.DEBUG = True
    first, _ = crosslisted(a_request.term, 8)
    a_request.course = first.course
    a_request.requested_section = first
    a_request.save()
    StudentSubmission.objects.create(request=a_request, answers=[{
        "id": "preferred_sections", "value": [first.pk],
    }])
    outcomes = tmp_path / "department.csv"
    outcomes.write_text(f"request_id,outcome,placed_crn\nr,placed_requested,{first.crn}\n")
    paired = tmp_path / "inputs.json"
    paired.write_text(json.dumps({
        "term": a_request.term.code, "allocator_revision": pr70.REVISION,
        "fitted_artifact_sha256": pr70.FITTED_SHA256,
        "artifact_sha256": hashlib.sha256(
            demo_tree.ARTIFACT.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "requests": {"r": {}},
    }))
    monkeypatch.setattr(demo_tree, "_roster", lambda term: {
        "r": Request.objects.select_related("course", "student").get(pk=a_request.pk),
    })

    def build(term, *args, **kwargs):
        available = ledger(term, replay=True)[first.pk]["starting_available"]
        if not available and fail_during_fault:
            raise services.WorkflowError("Injected interruption after room evidence loss")
        return {"allocations": {str(a_request.pk): {
            "section_id": first.pk if available else None,
            "review": "" if available else "Unverified room evidence",
        }}, "paths": {str(a_request.pk): []}}

    monkeypatch.setattr(pr70, "build", build)
    output = tmp_path / "report.json"
    kwargs = {"term": a_request.term.code, "prepared_inputs": paired,
              "department_decisions": outcomes, "output": output, "rooms": 1}
    if fail_during_fault:
        with pytest.raises(CommandError, match="Injected interruption"):
            call_command("audit_operating_constraint", **kwargs)
        assert not output.exists()
    else:
        call_command("audit_operating_constraint", **kwargs)
        report = json.loads(output.read_bytes())
        assert report["phases"]["partial_room_evidence_loss"][
            "new_proposals_in_now_blocked_sections"] == 0
        assert report["phases"]["restored_original_evidence"][
            "summary"]["new_seat_suggestions"] == 1
        assert a_request.student.pseudonym not in output.read_text()
    assert a_request.term.setup_rooms.get(room="Shared 101").status == "confirmed"
    assert ledger(a_request.term, replay=True)[first.pk]["starting_available"] == 7
    a_request.refresh_from_db()
    assert a_request.granted_section_id is None
    assert not a_request.student.current_sections.exists()

import hashlib
import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from core.models import Request
from workflow import demo_tree, pr70, services
from workflow.setup_models import StudentSubmission


@pytest.mark.django_db
@pytest.mark.parametrize("fail_during_fault", [False, True])
def test_fault_audit_restores_preferences_and_rolls_back_on_failure(
    a_request, monkeypatch, tmp_path, settings, fail_during_fault,
):
    settings.DEBUG = True
    submission = StudentSubmission.objects.create(request=a_request, answers=[{
        "id": "preferred_sections", "value": [a_request.requested_section_id],
    }, {"id": "any_section", "value": "no"}])
    answers = submission.answers
    preferred = a_request.requested_section_id
    outcomes = tmp_path / "outcomes.csv"
    outcomes.write_text("request_id,outcome,placed_crn\n"
                        f"r,placed_requested,{a_request.requested_section.crn}\n")
    paired = tmp_path / "paired.json"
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

    def build(term, roster, *args, **kwargs):
        row = roster["r"]
        if row.requested_section_id is None and fail_during_fault:
            raise services.WorkflowError("Injected experiment failure")
        section = row.requested_section_id
        return {"allocations": {str(row.pk): {
            "section_id": section, "review": "" if section else "Missing recorded preference",
        }}, "paths": {str(row.pk): []}}

    monkeypatch.setattr(pr70, "build", build)
    output = tmp_path / "experiment.json"
    kwargs = {"term": a_request.term.code, "department_decisions": outcomes,
              "prepared_inputs": paired, "cases": 1, "output": output}
    if fail_during_fault:
        with pytest.raises(CommandError, match="Injected experiment failure"):
            call_command("audit_failure_recovery", **kwargs)
        assert not output.exists()
    else:
        call_command("audit_failure_recovery", **kwargs)
        report = json.loads(output.read_bytes())
        assert report["selected_case_outcomes"]["baseline"]["new_suggestions"] == 1
        assert report["selected_case_outcomes"]["missing_preferences"]["new_suggestions"] == 0
        assert report["selected_case_outcomes"]["restored_original_preferences"][
            "new_suggestions"] == 1
        assert report["controls"]["transaction_rolled_back"] is True
        assert a_request.student.pseudonym not in output.read_text()
    a_request.refresh_from_db()
    submission.refresh_from_db()
    assert a_request.requested_section_id == preferred
    assert submission.answers == answers
    assert a_request.granted_section_id is None
    assert not a_request.student.current_sections.exists()

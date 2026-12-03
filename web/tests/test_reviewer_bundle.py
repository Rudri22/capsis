import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from workflow import demo_tree, pr70
from workflow.management.commands.export_reviewer_bundle import export
from workflow.setup_models import StudentSubmission


@pytest.mark.django_db
def test_private_bundle_strips_contacts_notes_accounts_and_original_student_codes(
    a_request, admin_user, monkeypatch, tmp_path,
):
    original_code = a_request.student.pseudonym
    StudentSubmission.objects.create(request=a_request, user=admin_user,
                                     reason="private-reason-must-not-export", answers=[
        {"id": "replay_reference", "value": "r"},
        {"id": "replay_source", "value": demo_tree.SUBMISSION_SOURCE},
        {"id": "preferred_sections", "value": [a_request.requested_section_id]},
        {"id": "student_id", "value": "202612345"},
        {"id": "email", "value": "private-contact@example.invalid"},
        {"id": "note", "value": "private-note-must-not-export"},
    ])
    a_request.student.current_sections.add(a_request.requested_section)
    monkeypatch.setattr(demo_tree, "_roster", lambda term: {"r": a_request})
    paired = tmp_path / "paired.json"
    paired.write_text(json.dumps({
        "term": a_request.term.code, "allocator_revision": pr70.REVISION,
        "fitted_artifact_sha256": pr70.FITTED_SHA256,
        "artifact_sha256": hashlib.sha256(
            demo_tree.ARTIFACT.read_bytes().replace(b"\r\n", b"\n")).hexdigest(),
        "requests": {"r": {"student": original_code, "course": a_request.course.code}},
    }))
    outcomes = tmp_path / "department.csv"
    outcomes.write_text("request_id,outcome,placed_crn\n"
                        f"r,placed_requested,{a_request.requested_section.crn}\n")
    expected = tmp_path / "expected.json"
    expected.write_text(json.dumps({"summary": {"tree_allocator": {"requests": 1}},
                                    "section_distributions": {}, "fresh_timetable_audit": {}}))
    output = tmp_path / "bundle"
    manifest = export(a_request.term, paired, outcomes, expected, output)
    text = "".join(path.read_text() for path in output.iterdir())
    for private in (original_code, "202612345", "private-contact@example.invalid",
                    "private-note-must-not-export", "private-reason-must-not-export",
                    admin_user.password):
        assert private not in text
    assert manifest["requests"] == 1
    fixture = json.loads((output / "fixture.json").read_bytes())
    user = next(row for row in fixture if row["model"] == "auth.user")["fields"]
    assert user["password"] == "!" and user["is_active"] is False
    snapshot = next(row for row in fixture if row["model"] == "workflow.resissnapshot")
    assert snapshot["fields"]["courses"][0]["meetings"]


def test_verifier_rejects_changed_data_before_creating_an_environment(tmp_path, monkeypatch):
    path = Path(__file__).resolve().parents[2] / "scripts/reproduce_fall.py"
    spec = importlib.util.spec_from_file_location("review_verifier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    hashes = {}
    for name in module.FILES:
        (bundle / name).write_text("original")
        hashes[name] = hashlib.sha256(b"original").hexdigest()
    (bundle / "manifest.json").write_text(json.dumps({
        "format": 1, "files_sha256": hashes, "runtime_sha256": {},
    }))
    (bundle / "fixture.json").write_text("modified")
    output = tmp_path / "execution"
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", [str(path), "--bundle", str(bundle), "--output", str(output)])
    with pytest.raises(ValueError, match="checksum mismatch"):
        module.main()
    assert not output.exists()
    assert module.compare({"count": 1, "rate": .25}, {"count": 1, "rate": .25 + 1e-10})
    assert not module.compare({"count": 2}, {"count": 1})
    assert not module.compare({"count": 1.000000001}, {"count": 1})
    assert not module.compare(True, 1)

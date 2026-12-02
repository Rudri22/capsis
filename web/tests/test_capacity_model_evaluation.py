import hashlib
import json
from pathlib import Path

import pytest
from django.core.management.base import CommandError

from core.models import Request, Student
from workflow import demo_tree, pr70
from workflow.management.commands import evaluate_capacity_model
from workflow.management.commands.evaluate_capacity_model import evaluate

pytestmark = pytest.mark.django_db


def test_offline_model_comparison_leaves_department_history_unchanged(
    a_request, monkeypatch, tmp_path
):
    baseline = json.loads(demo_tree.ARTIFACT.read_bytes())
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(baseline), encoding="utf-8")
    paired = tmp_path / "inputs.json"
    paired.write_text(json.dumps({
        "artifact_sha256": hashlib.sha256(candidate.read_bytes()).hexdigest(),
        "requests": {"reference": {}},
    }), encoding="utf-8")
    decisions = tmp_path / "department.csv"
    decisions.write_text(
        "request_id,outcome,placed_crn\nreference,placed_requested,"
        + a_request.requested_section.crn + "\n", encoding="utf-8",
    )
    monkeypatch.setattr(demo_tree, "_roster", lambda term: {"reference": a_request})
    monkeypatch.setattr(demo_tree, "PREPARED_INPUTS", paired)
    observed = []

    def build(*args, **kwargs):
        observed.append(kwargs)
        return {"allocations": {str(a_request.pk): {
            "section_id": a_request.requested_section_id, "review": "",
        }}}

    monkeypatch.setattr(pr70, "build", build)
    audit_before = a_request.term.audit_set.count()
    report = evaluate(a_request.term, candidate, paired, decisions, tmp_path / "comparison")
    assert a_request.term.audit_set.count() == audit_before
    assert observed == [{"existing_reviews": {}, "existing_recommendations": {}}] * 2
    assert report["summary"]["baseline"]["exact_department_crn_matches"] == 1
    assert report["deployment_decision"] == "retain_current_model"
    assert a_request.student.current_sections.count() == 0
    assert Path(tmp_path / "comparison/website_comparison.json").exists()


def test_model_comparison_rejects_a_mismatched_artifact_before_running_allocator(
    a_request, monkeypatch, tmp_path
):
    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(demo_tree.ARTIFACT.read_bytes())
    paired = tmp_path / "inputs.json"
    paired.write_text(json.dumps({"artifact_sha256": "wrong", "requests": {}}))
    monkeypatch.setattr(demo_tree, "_roster", lambda term: {"reference": a_request})
    with pytest.raises(CommandError, match="do not match"):
        evaluate(a_request.term, candidate, paired, tmp_path / "unused.csv", tmp_path / "output")
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize(
    ("baseline_sections", "candidate_sections", "baseline_spread", "candidate_spread", "expected"),
    [
        ((0, 0), (0, None), 100, 0, "retain_current_model"),
        ((0, None), (0, 0), 0, 100, "requires_review"),
        ((0, 0), (1, 1), 30, 10, "requires_review"),
        ((0, 0), (1, 1), 10, 10, "retain_current_model"),
        ((1, 1), (0, 0), 10, 10, "requires_review"),
    ],
)
def test_comparison_prioritizes_course_access_then_balance_then_agreement(
    a_request, sections, monkeypatch, tmp_path,
    baseline_sections, candidate_sections, baseline_spread, candidate_spread, expected,
):
    other = Request.objects.create(
        term=a_request.term, course=a_request.course,
        student=Student.objects.create(pseudonym="S-comparison", major="ECE", class_level=3),
        requested_section=sections[0], error_type="capacity",
    )
    roster = {"first": a_request, "second": other}
    candidate = tmp_path / "candidate.json"
    candidate.write_bytes(demo_tree.ARTIFACT.read_bytes())
    paired = tmp_path / "inputs.json"
    paired.write_text(json.dumps({
        "artifact_sha256": evaluate_capacity_model.fingerprint(candidate),
        "requests": dict.fromkeys(roster, {}),
    }), encoding="utf-8")
    decisions = tmp_path / "department.csv"
    decisions.write_text(
        "request_id,outcome,placed_crn\n"
        + "".join(f"{key},placed_requested,{sections[0].crn}\n" for key in roster),
        encoding="utf-8",
    )
    monkeypatch.setattr(demo_tree, "_roster", lambda term: roster)
    monkeypatch.setattr(demo_tree, "PREPARED_INPUTS", paired)
    assignments = iter((baseline_sections, candidate_sections))

    def build(*args, **kwargs):
        return {"allocations": {
            str(row.pk): {
                "section_id": sections[index].pk if index is not None else None,
                "review": "Staff review" if index is None else "",
            }
            for row, index in zip(roster.values(), next(assignments), strict=True)
        }}

    monkeypatch.setattr(pr70, "build", build)
    spreads = iter((baseline_spread, candidate_spread))
    monkeypatch.setattr(evaluate_capacity_model, "room_fill_spread", lambda *args: next(spreads))
    report = evaluate(a_request.term, candidate, paired, decisions, tmp_path / "results")
    assert report["deployment_decision"] == expected

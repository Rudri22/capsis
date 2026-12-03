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


def test_pr70_staff_reasons_follow_the_current_tree_without_thresholds():
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    features = {field: 0 for field in artifact["input_columns"]}
    features["major"] = "CCE"
    bullets = demo_tree.explanation_bullets(features, artifact)
    assert bullets
    assert len(bullets) <= 5
    assert all(sentence.endswith(".") for sentence in bullets)
    assert not any("7.5" in sentence or "threshold" in sentence for sentence in bullets)
    assert "No clash-free alternative section was available." in bullets


@pytest.mark.django_db
def test_request_sidebar_starts_with_model_decision_and_bullet_reasons(
    client, a_request, admin_user, monkeypatch
):
    from django.urls import reverse

    from workflow.setup_models import StudentSubmission

    StudentSubmission.objects.create(request=a_request, answers=[{
        "id": "preferred_sections", "label": "Preferred CRNs",
        "value": [a_request.requested_section_id], "display": "Section 1",
    }])
    monkeypatch.setattr(demo_tree, "saved_run", lambda term: {
        "recommendations": {str(a_request.pk): "requested section"},
        "decision_reasons": {
            str(a_request.pk): ["A clash-free alternative section was available."],
        },
    })
    client.force_login(admin_user)
    response = client.get(reverse("workflow:request", args=[a_request.pk]), {
        "term": a_request.term_id, "drawer": "1",
    })
    assert response.status_code == 200
    content = response.content.decode()
    assert "<h3>Model decision</h3>" in content
    assert '<ul class="request-review-checks">' in content
    assert "A clash-free alternative section was available." in content
    assert "Preferred CRNs" not in content
    assert "Why this section was recommended" not in content
    assert "<dt>Request reason</dt>" not in content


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


@pytest.mark.parametrize("term,season", [("202710", "fall"), ("202720", "spring")])
@pytest.mark.parametrize("prediction", ["requested section", "another section"])
def test_selected_policy_preserves_tree_route_despite_better_balance(term, season, prediction):
    request = {"request_id": "r1", "term_code": term, "prediction": prediction,
               "requested_crn": "12345", "requested_crns": ["12345"], "any_section": False,
               "semester_type": season, "class_level": "E4", "technical_elective": None,
               "submitted_at": "2026-01-01T10:00:00Z"}
    options = [{"request_id": "r1", "term_code": term, "crn": crn,
                "section_resource": "section:" + crn, "room_resources": ["room:" + crn],
                "hard_failure": False, "clash": False} for crn in ("12345", "12346")]
    resources = {"section:12345": {"remaining": 2, "capacity": 10, "occupied": 8,
                                   "balance_group": "course"},
                 "section:12346": {"remaining": 8, "capacity": 10, "occupied": 2,
                                   "balance_group": "course"},
                 "room:12345": {"remaining": 2}, "room:12346": {"remaining": 8}}
    runner = Path(pr70.__file__).with_name("pr70_runner.py")
    process = subprocess.run([sys.executable, str(runner)],
                             input=json.dumps({"term": term, "requests": [request],
                                               "options": options, "resources": resources}),
                             text=True, capture_output=True, check=True, timeout=30)
    result = json.loads(process.stdout)
    assert result["allocation_policy"] == pr70.ALLOCATION_POLICY
    expected = "12345" if prediction == "requested section" else "12346"
    assert [o["crn"] for o in result["proposals"]] == [expected]
    assert result["tree_category_departures"] == []
    objectives = result["optimizer_diagnostics"]["completed_objectives"]
    assert objectives.index("balance_spread") < objectives.index("score")


def test_unfinished_balance_does_not_claim_timestamps_are_missing():
    vendor = Path(pr70.__file__).with_name("pr70_vendor")
    code = '''
import sys,json
from dataclasses import replace
sys.path.insert(0,sys.argv[1])
import joint_stage as stage
real_allocate=stage.allocate
def unfinished(*args,**kwargs):
    solved=real_allocate(*args,**kwargs)
    return replace(solved,optimal=False,
                   completed_objectives=('placements','priority','balance'),
                   stopped_at='balance_spread')
stage.allocate=unfinished
requests=[dict(request_id=str(i),term_code='202720',prediction='requested section',
               requested_crn='12345',requested_crns=['12345'],any_section=False,
               semester_type='spring',class_level='E4',technical_elective=None,
               submitted_at=f'2026-01-01T10:0{i}:00Z') for i in range(2)]
options=[dict(request_id=str(i),term_code='202720',crn='12345',
              section_resource='section',room_resources=['room'],
              hard_failure=False,clash=False) for i in range(2)]
result=stage.propose('202720',requests,options,
                     {'section':stage.Resource(1),'room':stage.Resource(1)},
                     resource_term_code='202720',
                     allocation_policy='tree-classification-preserved-v1')
print(json.dumps(result))
'''
    process = subprocess.run([sys.executable, "-c", code, str(vendor)], text=True,
                             capture_output=True, check=True, timeout=30)
    result = json.loads(process.stdout)
    assert result["staff_review"]
    assert all("time limit" in reason for reason in result["staff_review"].values())
    assert all("missing" not in reason for reason in result["staff_review"].values())


@pytest.mark.parametrize("prediction,available_crns", [
    ("requested section", ["12346"]),
    ("another section", ["12345"]),
])
def test_selected_policy_never_falls_back_across_tree_classes(prediction, available_crns):
    request = dict(request_id="r", term_code="202710", prediction=prediction,
                   requested_crn="12345", requested_crns=["12345"], any_section=False,
                   semester_type="fall", class_level="E4", technical_elective=None,
                   submitted_at="2026-01-01T10:00:00Z")
    options = [dict(request_id="r", term_code="202710", crn=crn,
                    section_resource="section:" + crn, room_resources=["room:" + crn],
                    hard_failure=False, clash=False) for crn in available_crns]
    resources = {key: {"remaining": 1} for crn in available_crns
                 for key in ("section:" + crn, "room:" + crn)}
    runner = Path(pr70.__file__).with_name("pr70_runner.py")
    result = subprocess.run([sys.executable, str(runner)], input=json.dumps({
        "term": "202710", "requests": [request], "options": options,
        "resources": resources,
    }), text=True, capture_output=True, check=True, timeout=30)
    output = json.loads(result.stdout)
    assert output["proposals"] == []
    assert output["staff_review"]["r"]
    assert output["tree_category_departures"] == []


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
    monkeypatch.setattr(demo_tree, "explanation_bullets", lambda features, artifact: [
        "The course had enough published seats for its requests.",
    ])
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
    assert not captured  # A standing hold does not rewrite the tree or enter allocation.
    assert result["capacity_plan"][section.crn]["suggested_extra_seats"] == 1
    # The historical ceiling of two no longer hides two of the four physical places.
    assert result["capacity_policy"] == pr70.CAPACITY_POLICY
    assert "standing needs department review" in result["allocations"][str(a_request.pk)]["review"]
    assert result["recommendations"][str(a_request.pk)] == "requested section"
    assert result["tree_predictions"][str(a_request.pk)] == "requested section"
    a_request.refresh_from_db()
    assert a_request.granted_section_id is None
    assert not a_request.student.current_sections.exists()


@pytest.mark.django_db
def test_pr70_existing_registration_does_not_enter_seat_competition(a_request, monkeypatch):
    a_request.student.current_sections.add(a_request.requested_section)
    monkeypatch.setattr(pr70, "table", lambda name, field: {})
    monkeypatch.setattr(demo_tree, "review_records", lambda term: {})
    monkeypatch.setattr(demo_tree, "results", lambda term: {})

    def unexpected_solver(*args, **kwargs):
        pytest.fail("Existing registration must not consume another allocation slot")

    monkeypatch.setattr(pr70.subprocess, "run", unexpected_solver)
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    features = {field: 0 for field in artifact["input_columns"]}
    features["major"] = "CCE"
    entry = {"student": a_request.student.pseudonym, "course": a_request.course.code,
             "features": features}
    result = pr70.build(a_request.term, {"source1": a_request}, artifact, {
        "requests": {"source1": entry},
    })
    outcome = result["allocations"][str(a_request.pk)]
    assert outcome["section_id"] is None
    assert "no duplicate seat is needed" in outcome["review"]
    assert result["input_features"][str(a_request.pk)] == features

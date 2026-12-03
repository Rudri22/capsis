"""Student context and internal decision reasons stay separate and survive review."""

import pytest
from django.urls import reverse

from workflow import demo_tree, services
from workflow.models import Audit
from workflow.setup_models import StudentSubmission

pytestmark = pytest.mark.django_db


@pytest.fixture
def review_case(a_request, sections, admin_user, client, monkeypatch):
    from tests.test_workflow import sourced_headroom

    for section in sections:
        sourced_headroom(section, left=4, enrolled=18, public=18, room=22)
    monkeypatch.setattr(demo_tree, "available", lambda term: True)
    monkeypatch.setattr(demo_tree, "saved_run", lambda term: {
        "recommendations": {str(a_request.pk): "requested section"},
    })
    client.force_login(admin_user)
    return a_request


def test_student_notes_are_deduplicated_escaped_and_in_sidebar(client, review_case):
    row = review_case
    StudentSubmission.objects.create(request=row, reason="Please review my timetable.", answers=[
        {"id": "note", "value": " Please review my timetable. "},
        {"id": "explanation", "value": "<script>alert(1)</script>\nSecond line"},
    ])
    response = client.get(reverse("workflow:request", args=[row.pk]), {
        "term": row.term_id, "drawer": "1",
    })
    html = response.content.decode()
    assert response.context["student_notes"] == [
        "Please review my timetable.", "<script>alert(1)</script>\nSecond line",
    ]
    assert html.count("Please review my timetable.") == 1
    assert "&lt;script&gt;alert(1)&lt;/script&gt;<br>Second line" in html
    assert html.index('id="request-student-note-heading"') < html.index("Model decision")


@pytest.mark.parametrize("agreed", [True, False])
def test_decision_reason_saves_and_edits_without_spending_twice(
    client, review_case, admin_user, agreed,
):
    row = review_case
    route = reverse("workflow:demo_decision", args=[row.pk]) + f"?term={row.term_id}&drawer=1"
    response = client.post(route, {"decision": "agree" if agreed else "disagree",
                                  "section": row.requested_section_id,
                                  "reason": "  Department reviewed the timetable.  "},
                           HTTP_HX_REQUEST="true", follow=True)
    assert response.status_code == 200
    record = demo_tree.review_records(row.term)[row.pk]
    assert record["agreed"] is agreed
    assert record["reason"] == "Department reviewed the timetable."
    before = demo_tree.section_balances(row.term, demo_tree.results(row.term),
                                       demo_tree.review_records(row.term))[0]
    response = client.post(route, {"decision": "save_reason", "reason": "Updated explanation"},
                           HTTP_HX_REQUEST="true", follow=True)
    assert response.status_code == 200
    updated = demo_tree.review_records(row.term)[row.pk]
    assert updated["agreed"] is agreed
    assert updated["reason"] == "Updated explanation"
    assert before == demo_tree.section_balances(row.term, demo_tree.results(row.term),
                                               demo_tree.review_records(row.term))[0]
    assert b"Updated explanation" in response.content
    assert b">Save reason</button>" not in response.content
    assert b'hx-trigger="change"' in response.content
    saved_response = client.post(route + "&reason_only=1", {
        "decision": "save_reason", "reason": "Autosaved explanation",
    }, HTTP_HX_REQUEST="true")
    assert saved_response.status_code == 200
    assert b"Reason saved" in saved_response.content
    assert b"request-review-sheet" not in saved_response.content
    assert demo_tree.review_records(row.term)[row.pk]["reason"] == "Autosaved explanation"
    refused = client.post(route + "&reason_only=1", {
        "decision": "save_reason", "reason": "x" * 1001,
    }, HTTP_HX_REQUEST="true")
    assert b"Not saved:" in refused.content
    assert b'role="alert"' in refused.content
    assert demo_tree.review_records(row.term)[row.pk]["reason"] == "Autosaved explanation"
    audits = Audit.objects.filter(term=row.term, action=demo_tree.REVIEW_ACTION).count()
    demo_tree.update_review_reason(row.term, admin_user, row.pk, "Autosaved explanation")
    assert Audit.objects.filter(term=row.term, action=demo_tree.REVIEW_ACTION).count() == audits
    row.refresh_from_db()
    assert row.granted_section_id is None


def test_long_reason_refused_without_a_decision(review_case, admin_user):
    row = review_case
    with pytest.raises(services.WorkflowError, match="1,000"):
        demo_tree.review(row.term, admin_user, row.pk, False, reason="x" * 1001)
    assert not demo_tree.review_records(row.term)


def test_restore_source_notes_keeps_existing_and_is_repeatable(review_case, monkeypatch, tmp_path):
    import json

    from django.core.management import call_command

    row = review_case
    reference = row.term.code + "-0001"
    monkeypatch.setattr(demo_tree, "_roster", lambda term: {reference: row})
    submission = StudentSubmission.objects.create(request=row)
    source = tmp_path / "notes.json"
    source.write_text(json.dumps({reference: "Original form explanation"}))
    call_command("restore_student_notes", term=row.term.code, notes_file=source)
    submission.refresh_from_db()
    assert submission.reason == "Original form explanation"
    submission.reason = "Preserve later correction"
    submission.save()
    call_command("restore_student_notes", term=row.term.code, notes_file=source)
    submission.refresh_from_db()
    assert submission.reason == "Preserve later correction"

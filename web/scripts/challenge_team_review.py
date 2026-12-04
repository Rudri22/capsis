"""Exercise stale room evidence and decision export in a fresh synthetic review."""

import io
import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from openpyxl import load_workbook

from core.models import Term
from workflow import demo_tree
from workflow.setup_models import SemesterRoom


def run():
    if (
        settings.SESSION_COOKIE_NAME != "capsis_criterion10_session"
        or settings.WORKFLOW_EMAIL_ENABLED
    ):
        raise RuntimeError("Run with the generated synthetic reviewer manage.py.")

    term = Term.objects.get(code="202710")
    request = term.requests.get(student__pseudonym="UI-DEMO-01")
    actor = get_user_model().objects.get(username="reviewer_admin")
    if not term.audit_set.filter(
        action="historical_requests_replayed", data__synthetic=True
    ).exists() or demo_tree.has_generated(term) or demo_tree.review_records(term):
        raise RuntimeError("Generate a fresh synthetic reviewer fixture first.")

    room = SemesterRoom.objects.get(
        term=term, room="Review Shared 101", status="confirmed", capacity=40
    )
    requested = term.sections.get(crn="99001")
    cross_list = term.sections.get(crn="99601")
    original_registrations = list(request.student.current_sections.values_list("crn", flat=True))
    client = Client()
    client.force_login(actor)
    query = f"?term={term.pk}"
    generate = reverse("workflow:action") + query
    review = reverse("workflow:demo_decision", args=[request.pk]) + query + "&drawer=1"
    export = reverse("workflow:review_decisions_export") + query + "&course=EECE+490"

    generation = client.post(generate, {"action": "generate_demo_decisions"}, follow=True)
    assert generation.status_code == 200
    result = demo_tree.results(term)
    assert result == {str(request.pk): "another section"}
    original_run = demo_tree.saved_run(term)
    assert client.get(export).status_code == 409

    payload = {
        "decision": "agree",
        "section": requested.pk,
        "reason": "Requested section fits after room confirmation.",
    }
    room.status = "uncertain"
    room.save(update_fields=["status"])
    refused = client.post(review, payload, HTTP_HX_REQUEST="true", follow=True)
    assert refused.status_code == 200
    assert b"no verified room space" in refused.content
    assert not demo_tree.review_records(term)
    assert client.get(export).status_code == 409

    room.status = "confirmed"
    room.save(update_fields=["status"])
    for _ in range(2):
        approved = client.post(review, payload, HTTP_HX_REQUEST="true", follow=True)
        assert approved.status_code == 200
    records = demo_tree.review_records(term)
    assert records[request.pk]["section_id"] == requested.pk
    assert term.audit_set.filter(action=demo_tree.REVIEW_ACTION).count() == 1
    balances, _ = demo_tree.section_balances(term, result, records)
    assert balances[requested.pk]["available"] == balances[cross_list.pk]["available"] == 6
    assert demo_tree.saved_run(term) == original_run
    final_registrations = list(request.student.current_sections.values_list("crn", flat=True))
    assert final_registrations == original_registrations

    response = client.get(export)
    assert response.status_code == 200
    with io.BytesIO(response.content) as workbook_file:
        workbook = load_workbook(workbook_file, read_only=True)
        headers, values = list(workbook.active.values)
        row = dict(zip(headers, values, strict=True))
        workbook.close()
    assert row["Requested CRNs"] == row["Given CRN"] == "99001"
    assert row["Decision"] == "Accepted"
    assert row["Department note"] == payload["reason"]

    return {
        "synthetic": True,
        "all_checks_passed": True,
        "original_recommendation": "another section",
        "unconfirmed_room_blocked_approval": True,
        "incomplete_export_status": 409,
        "capacity_after_one_agreement": 6,
        "duplicate_approval_added_reservations": 0,
        "completed_export_status": response.status_code,
        "requested_crn": row["Requested CRNs"],
        "given_crn": row["Given CRN"],
        "department_note_verified": True,
        "official_registration_unchanged": True,
    }


print(json.dumps(run(), indent=2))

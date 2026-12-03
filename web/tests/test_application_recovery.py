"""Fresh synthetic review, stale capacity refusal, recovery and idempotent approval."""

import pytest
from django.urls import reverse

from tests.test_physical_capacity import crosslisted
from workflow import demo_tree
from workflow.setup_models import SemesterRoom

pytestmark = pytest.mark.django_db


def test_review_refuses_changed_room_then_recovers_without_double_spending(
    a_request, admin_user, client, monkeypatch,
):
    term = a_request.term
    first, second = crosslisted(term, 8)
    a_request.requested_section = first
    a_request.save(update_fields=["requested_section"])
    monkeypatch.setattr(demo_tree, "available", lambda term: True)
    monkeypatch.setattr(demo_tree, "results", lambda term: {
        str(a_request.pk): "requested section",
    })
    client.force_login(admin_user)
    query = f"?term={term.pk}&drawer=1"
    view = reverse("workflow:request", args=[a_request.pk]) + query
    action = reverse("workflow:demo_decision", args=[a_request.pk]) + query
    response = client.get(view)
    assert response.status_code == 200
    assert b"data-review-capacity" in response.content
    before = term.audit_set.count()
    SemesterRoom.objects.filter(term=term, room="Shared 101").update(status="uncertain")
    form = {"decision": "agree", "section": first.pk}
    refused = client.post(action, form, HTTP_HX_REQUEST="true", follow=True)
    assert refused.status_code == 200
    assert b"no verified room space" in refused.content
    assert term.audit_set.count() == before
    assert not demo_tree.review_records(term)
    SemesterRoom.objects.filter(term=term, room="Shared 101").update(status="confirmed")
    accepted = client.post(action, form, HTTP_HX_REQUEST="true", follow=True)
    assert accepted.status_code == 200
    records = demo_tree.review_records(term)
    assert records[a_request.pk]["agreed"] is True
    assert records[a_request.pk]["section_id"] == first.pk
    balances, _ = demo_tree.section_balances(term, demo_tree.results(term), records)
    assert balances[first.pk]["available"] == balances[second.pk]["available"] == 6
    assert term.audit_set.count() == before + 1
    client.post(action, form, HTTP_HX_REQUEST="true", follow=True)
    assert term.audit_set.count() == before + 1
    a_request.refresh_from_db()
    assert a_request.granted_section_id is None
    assert not a_request.student.current_sections.exists()

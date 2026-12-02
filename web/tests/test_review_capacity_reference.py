import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from core.models import Course, Section
from workflow.course_capacity import review_capacity_rows
from workflow.physical_capacity import ledger, spend

pytestmark = pytest.mark.django_db


def test_request_reference_uses_the_actual_course_even_with_a_stale_course_filter(
    client, a_request, admin_user, sections
):
    other = Course.objects.create(code="EECE 999", title="Another course", level=900)
    Section.objects.create(term=a_request.term, course=other, number="1", crn="59999")
    client.force_login(admin_user)
    response = client.get(reverse("workflow:request", args=[a_request.pk]), {
        "term": a_request.term_id, "course": other.code, "drawer": "1",
    })
    assert response.status_code == 200
    assert {s.pk for s in response.context["review_capacity_sections"]} == {s.pk for s in sections}
    assert b"data-review-capacity" in response.content
    assert b"CRN 59999" not in response.content


def test_reference_sections_use_natural_number_order(client, a_request, admin_user):
    for number in ("10", "3"):
        Section.objects.create(term=a_request.term, course=a_request.course, number=number,
                               crn="510" + number.zfill(2))
    client.force_login(admin_user)
    response = client.get(reverse("workflow:request", args=[a_request.pk]), {
        "term": a_request.term_id, "drawer": "1",
    })
    assert [s.number for s in response.context["review_capacity_sections"]] == ["1", "2", "3", "10"]


def test_reference_includes_crosslisted_agreements_in_shared_usage(a_request):
    from tests.test_physical_capacity import crosslisted

    first, second = crosslisted(a_request.term, 8)
    balances, _ = spend(ledger(a_request.term), {first.pk: 1, second.pk: 2})
    row = next(s for s in review_capacity_rows(a_request.term, first.course, balances)
               if s.pk == first.pk)
    assert row.display_seats["starting_available"] == 7
    assert row.display_seats["approved"] == 1
    assert row.extra_seats_used == 3
    assert row.reference_shared_enrolled == 33
    assert row.reference_shared_agreed == 3
    assert row.reference_capacity == 40
    html = render_to_string("workflow/request_capacity_reference.html", {
        "row": a_request, "term": a_request.term, "review_capacity_sections": [row],
    })
    assert "combined enrollment" in html
    assert "4 remaining across linked courses" in html
    assert "−3</span>" in html

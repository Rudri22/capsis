"""SCRUM-23: review queue filters, pseudonym search, sorting, pagination and access."""

from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse

from core.models import Course, Request, Student
from review.views import PAGE_SIZE

HTMX = {"HTTP_HX_REQUEST": "true"}
URL = "/review/"


@pytest.fixture
def staff_client(client, staff_user):
    client.force_login(staff_user)
    return client


def _make(term, pseudonym, course, *, class_code="E3", status="pending",
          error_type="capacity", minutes=0):
    student, _ = Student.objects.get_or_create(
        pseudonym=pseudonym,
        defaults={"major": "CCE", "class_code": class_code, "class_level": 3},
    )
    return Request.objects.create(
        term=term, student=student, course=course, error_type=error_type, status=status,
        submitted_at=datetime(2025, 11, 20, tzinfo=UTC) + timedelta(minutes=minutes),
    )


@pytest.fixture
def mixed_queue(term, course):
    other = Course.objects.create(code="EECE 330", title="Data Structures", level=300)
    return {
        "a": _make(term, "S-alpha01", course, class_code="E3", status="pending", minutes=1),
        "b": _make(term, "S-bravo02", course, class_code="E4", status="suggested",
                   error_type="class", minutes=2),
        "c": _make(term, "S-charl03", other, class_code="E3", status="approved",
                   error_type="prereq", minutes=3),
        "d": _make(term, "S-delta04", other, class_code="E2", status="rejected",
                   error_type="major", minutes=4),
    }


def _pseudonyms(response):
    return [r.student.pseudonym for r in response.context["page"]]


def test_route_is_unchanged():
    assert reverse("review:queue") == URL


# --- access ---------------------------------------------------------------------------------

def test_anonymous_user_is_sent_to_login(client, mixed_queue):
    response = client.get(URL, {"status": "pending"}, **HTMX)
    assert response.status_code == 302 and "login" in response["Location"]


def test_user_without_role_cannot_filter_the_queue(client, django_user_model, mixed_queue):
    client.force_login(django_user_model.objects.create_user("norole", password="x-9-pass-word"))
    assert client.get(URL, {"q": "alpha"}, **HTMX).status_code == 403


# --- filters --------------------------------------------------------------------------------

@pytest.mark.parametrize(
    "params, expected",
    [
        ({"course": "EECE 330"}, ["S-charl03", "S-delta04"]),
        ({"status": "suggested"}, ["S-bravo02"]),
        ({"error_type": "prereq"}, ["S-charl03"]),
        ({"class": "E3"}, ["S-alpha01", "S-charl03"]),
        ({"course": "EECE 490", "class": "E4"}, ["S-bravo02"]),
        ({"course": "EECE 330", "status": "pending"}, []),
    ],
)
def test_filters_narrow_the_queue(staff_client, mixed_queue, params, expected):
    assert _pseudonyms(staff_client.get(URL, params, **HTMX)) == expected


def test_search_matches_part_of_a_pseudonym_case_insensitively(staff_client, mixed_queue):
    assert _pseudonyms(staff_client.get(URL, {"q": "CHARL"}, **HTMX)) == ["S-charl03"]


def test_search_combines_with_filters(staff_client, mixed_queue):
    response = staff_client.get(URL, {"q": "S-", "course": "EECE 490"}, **HTMX)
    assert _pseudonyms(response) == ["S-alpha01", "S-bravo02"]


def test_unknown_filter_values_are_ignored_not_errors(staff_client, mixed_queue):
    response = staff_client.get(
        URL, {"status": "bogus", "error_type": "x", "class": "Z9", "course": "NOPE 1", "sort": "id"}
    )
    assert response.status_code == 200
    assert len(_pseudonyms(response)) == 4
    assert response.context["filters"] == {}


def test_empty_result_says_no_matches(staff_client, mixed_queue):
    response = staff_client.get(URL, {"q": "nobody"}, **HTMX)
    assert b"No requests match these filters." in response.content


# --- HTMX behaviour -------------------------------------------------------------------------

def test_htmx_request_returns_only_the_results_fragment(staff_client, mixed_queue):
    response = staff_client.get(URL, {"status": "pending"}, **HTMX)
    html = response.content.decode()
    assert "<html" not in html and 'id="queue-filters"' not in html
    assert 'id="queue-count"' in html and "S-alpha01" in html
    assert "HX-Request" in response["Vary"]


def test_htmx_response_pushes_a_clean_shareable_url(staff_client, mixed_queue):
    response = staff_client.get(
        URL, {"course": "EECE 490", "status": "", "q": "  ", "sort": "submitted"}, **HTMX
    )
    assert response["HX-Push-Url"] == "/review/?course=EECE+490"


def test_shared_url_renders_the_same_filtered_view_as_a_full_page(staff_client, mixed_queue):
    response = staff_client.get("/review/?course=EECE+330&sort=-submitted")
    html = response.content.decode()
    assert "<html" in html and 'id="queue-filters"' in html
    assert _pseudonyms(response) == ["S-delta04", "S-charl03"]
    assert '<option value="EECE 330" selected>' in html


def test_history_restore_gets_the_full_page(staff_client, mixed_queue):
    response = staff_client.get(URL, HTTP_HX_REQUEST="true", HTTP_HX_HISTORY_RESTORE_REQUEST="true")
    assert "<html" in response.content.decode()
    assert "HX-Push-Url" not in response


def test_filter_form_targets_the_results_without_reload(staff_client, mixed_queue):
    html = staff_client.get(URL).content.decode()
    assert 'hx-get="/review/"' in html and 'hx-target="#queue-results"' in html


# --- sorting and pagination -----------------------------------------------------------------

def test_default_order_is_oldest_first(staff_client, mixed_queue):
    expected = ["S-alpha01", "S-bravo02", "S-charl03", "S-delta04"]
    assert _pseudonyms(staff_client.get(URL)) == expected


@pytest.mark.parametrize(
    "sort, expected",
    [
        ("-submitted", ["S-delta04", "S-charl03", "S-bravo02", "S-alpha01"]),
        ("-student", ["S-delta04", "S-charl03", "S-bravo02", "S-alpha01"]),
        ("course", ["S-charl03", "S-delta04", "S-alpha01", "S-bravo02"]),
        ("status", ["S-charl03", "S-alpha01", "S-delta04", "S-bravo02"]),
    ],
)
def test_sorting(staff_client, mixed_queue, sort, expected):
    assert _pseudonyms(staff_client.get(URL, {"sort": sort}, **HTMX)) == expected


def test_sort_header_toggles_direction_and_keeps_filters(staff_client, mixed_queue):
    response = staff_client.get(URL, {"course": "EECE 490", "sort": "student"}, **HTMX)
    assert response.context["sort_links"]["student"] == "course=EECE+490&sort=-student"
    assert response.context["sort_links"]["course"] == "course=EECE+490&sort=course"


@pytest.fixture
def long_queue(term, course):
    return [_make(term, f"S-p{i:04d}", course, minutes=i) for i in range(PAGE_SIZE + 5)]


def test_pagination_splits_results_and_keeps_filters(staff_client, long_queue):
    first = staff_client.get(URL, {"course": "EECE 490"}, **HTMX)
    assert len(_pseudonyms(first)) == PAGE_SIZE
    assert first.context["page"].paginator.num_pages == 2
    assert "course=EECE+490&amp;page=2" in first.content.decode()

    second = staff_client.get(URL, {"course": "EECE 490", "page": 2}, **HTMX)
    assert _pseudonyms(second) == [f"S-p{i:04d}" for i in range(PAGE_SIZE, PAGE_SIZE + 5)]
    assert second["HX-Push-Url"] == "/review/?course=EECE+490&page=2"


def test_out_of_range_page_shows_the_last_page(staff_client, long_queue):
    response = staff_client.get(URL, {"page": 99})
    assert response.context["page"].number == 2


def test_filtering_resets_to_the_first_page(staff_client, long_queue):
    """The filter form never sends `page`, so a new filter always starts on page 1."""
    response = staff_client.get(URL, {"q": "S-p00"}, **HTMX)
    assert response.context["page"].number == 1


# --- status badges and row links ------------------------------------------------------------

def test_status_badges_use_the_status_styles(staff_client, mixed_queue):
    html = staff_client.get(URL).content.decode()
    for status in ("pending", "suggested", "approved", "rejected"):
        assert f'badge status-{status}' in html


def test_rows_are_not_links_until_the_review_screen_exists(staff_client, mixed_queue):
    """Task 7 adds review:detail; until then rows must not point to a 404."""
    html = staff_client.get(URL).content.decode()
    assert "data-href=" not in html and "queue-row-link" not in html


def test_rows_link_to_the_review_screen_once_it_exists(staff_client, mixed_queue, monkeypatch):
    monkeypatch.setattr("review.views._detail_url_pattern", lambda: "/review/{pk}/")
    html = staff_client.get(URL).content.decode()
    assert f'data-href="/review/{mixed_queue["a"].pk}/"' in html

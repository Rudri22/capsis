from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from django.test import Client
from django.urls import reverse
from kombu.exceptions import OperationalError

from core.models import Course, Request, Section, Term
from engine.feasibility import check_options
from engine.stub import RuleBasedScorer
from engine.tasks import generate_suggestions


def test_requested_non_clashing_section_ranks_first(a_request, sections):
    options = RuleBasedScorer().score(a_request, sections)
    best = max(options, key=lambda option: option.score)
    assert best.section == sections[0]
    assert "Requested section" in best.reasons
    assert all(0 <= option.score <= 1 and 1 <= len(option.reasons) <= 3 for option in options)


def _current(a_request, days="MWF", start=9 * 60, end=10 * 60, code="MATH 201"):
    course, _ = Course.objects.get_or_create(code=code, defaults={"level": 200})
    section = Section.objects.create(
        term=a_request.term, course=course, crn=f"9{start}{code[-3:]}", number="1",
        days=days, start_minute=start, end_minute=end,
    )
    a_request.student.current_sections.add(section)
    return section


def test_clashing_section_is_rejected_before_scoring(a_request, sections):
    """SCRUM-13 rule R5: a clash discards the option instead of only lowering its score."""
    _current(a_request)
    feasible, rejected = check_options(a_request, sections)
    assert feasible == [sections[1]]
    assert [(r.section, r.rule) for r in rejected] == [(sections[0], "R5")]
    assert "Time conflict" in rejected[0].detail


def test_back_to_back_section_is_not_a_clash(a_request, sections):
    _current(a_request, start=8 * 60, end=9 * 60)  # ends exactly when section 1 starts
    feasible, rejected = check_options(a_request, sections)
    assert feasible == sections and not rejected


def test_current_section_of_the_requested_course_is_ignored(a_request, sections):
    """Switching sections: the student's own section of the course is not a clash."""
    a_request.student.current_sections.add(sections[0])
    feasible, _ = check_options(a_request, sections)
    assert feasible == sections


def test_job_never_suggests_a_clashing_section(a_request, sections):
    _current(a_request)
    result = generate_suggestions.apply(args=[a_request.term_id]).get()
    assert result["generated"] == 1
    assert list(a_request.suggestions.values_list("section", flat=True)) == [sections[1].pk]


def test_request_clashing_with_every_section_stays_pending(a_request, sections):
    _current(a_request)
    _current(a_request, days="TR", start=11 * 60, end=12 * 60, code="PHYS 210")
    result = generate_suggestions.apply(args=[a_request.term_id]).get()
    a_request.refresh_from_db()
    assert result["blocked"] == 1 and result["generated"] == 0
    assert a_request.status == Request.Status.PENDING
    assert not a_request.suggestions.exists()


def test_enrollment_in_another_term_does_not_create_a_conflict(a_request, sections):
    term = Term.objects.create(code="202610", name="Previous fall", term_type="fall")
    old = Section.objects.create(
        term=term, course=a_request.course, crn="old", number="1",
        days="MWF", start_minute=9 * 60, end_minute=10 * 60,
    )
    a_request.student.current_sections.add(old)
    option = RuleBasedScorer().score(a_request, [sections[0]])[0]
    assert "No time conflict with current sections" in option.reasons


def test_room_slack_breaks_a_tie_and_scores_remain_bounded(a_request, sections):
    a_request.requested_section = None
    sections[0].room_capacity = 1000
    sections[1].room_capacity = 0
    options = RuleBasedScorer().score(a_request, sections)
    assert options[0].score > options[1].score
    assert all(0 <= option.score <= 1 for option in options)


def test_missing_schedule_and_capacity_are_explained(a_request, sections):
    sections[0].start_minute = None
    sections[0].room_capacity = None
    option = RuleBasedScorer().score(a_request, [sections[0]])[0]
    assert "Schedule incomplete; conflicts need manual checking" in option.reasons
    assert "Room capacity unavailable" in option.reasons


def test_job_stores_ranked_reasons_and_does_not_regenerate_reviewed_requests(a_request):
    first = generate_suggestions.apply(args=[a_request.term_id]).get()
    options = list(a_request.suggestions.order_by("rank"))
    assert first["generated"] == 1
    assert options[0].section == a_request.requested_section
    assert all(1 <= len(option.reasons) <= 3 for option in options)
    ids = [option.pk for option in options]
    a_request.status = Request.Status.APPROVED
    a_request.save(update_fields=["status"])
    second = generate_suggestions.apply(args=[a_request.term_id]).get()
    a_request.refresh_from_db()
    assert second["generated"] == 0
    assert a_request.status == Request.Status.APPROVED
    assert list(a_request.suggestions.order_by("rank").values_list("pk", flat=True)) == ids


def test_request_with_no_candidates_stays_pending(a_request, sections):
    Section.objects.filter(pk__in=[section.pk for section in sections]).delete()
    result = generate_suggestions.apply(args=[a_request.term_id]).get()
    a_request.refresh_from_db()
    assert result["skipped"] == 1
    assert a_request.status == Request.Status.PENDING
    assert not a_request.suggestions.exists()


def test_empty_term_finishes_without_error(term):
    result = generate_suggestions.apply(args=[term.pk]).get()
    assert result["total"] == result["generated"] == 0


@pytest.mark.parametrize("action", ["generate", "status"])
def test_staff_cannot_generate_or_read_job_status(client, staff_user, term, action):
    client.force_login(staff_user)
    if action == "generate":
        response = client.post(reverse("engine:generate"), {"term": term.pk})
    else:
        response = client.get(reverse("engine:status", args=[uuid4()]))
    assert response.status_code == 403


def test_admin_generate_queues_the_term_and_polls_every_second(
    client, admin_user, term, monkeypatch, settings
):
    settings.CELERY_TASK_ALWAYS_EAGER = False
    job_id = str(uuid4())
    queue = Mock(return_value=SimpleNamespace(id=job_id))
    monkeypatch.setattr("engine.views.generate_suggestions.apply_async", queue)
    client.force_login(admin_user)
    response = client.post(
        reverse("engine:generate"), {"term": term.pk}, HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 202
    queue.assert_called_once_with(args=[term.pk], retry=False)
    assert client.session["suggestion_jobs"][job_id] == term.pk
    assert client.session["active_suggestion_job"] == job_id
    assert b'hx-trigger="every 1s"' in response.content
    assert b'role="progressbar"' in response.content


def test_inline_development_mode_finishes_without_polling_redis(
    client, admin_user, term, monkeypatch, settings
):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    job = SimpleNamespace(successful=lambda: True, result={"generated": 2, "skipped": 0})
    monkeypatch.setattr("engine.views.generate_suggestions.apply_async", Mock(return_value=job))
    client.force_login(admin_user)
    response = client.post(
        reverse("engine:generate"), {"term": term.pk}, HTTP_HX_REQUEST="true"
    )
    assert response.headers["HX-Refresh"] == "true"
    assert "active_suggestion_job" not in client.session


def test_generation_requires_post_and_a_valid_term(client, admin_user, monkeypatch):
    queue = Mock()
    monkeypatch.setattr("engine.views.generate_suggestions.apply_async", queue)
    client.force_login(admin_user)
    assert client.get(reverse("engine:generate")).status_code == 405
    response = client.post(
        reverse("engine:generate"), {"term": "not-a-term"}, HTTP_HX_REQUEST="true"
    )
    assert b"Select an existing term" in response.content
    assert b"hx-get" not in response.content
    queue.assert_not_called()


def test_generation_requires_csrf(admin_user, term):
    client = Client(enforce_csrf_checks=True)
    client.force_login(admin_user)
    assert client.post(reverse("engine:generate"), {"term": term.pk}).status_code == 403


def test_broker_failure_shows_a_recoverable_message(client, admin_user, term, monkeypatch):
    monkeypatch.setattr(
        "engine.views.generate_suggestions.apply_async",
        Mock(side_effect=OperationalError("private broker address")),
    )
    client.force_login(admin_user)
    response = client.post(
        reverse("engine:generate"), {"term": term.pk}, HTTP_HX_REQUEST="true"
    )
    assert b"job service is unavailable" in response.content
    assert b"private broker address" not in response.content
    assert "active_suggestion_job" not in client.session


def test_failed_generation_can_retry_without_partial_suggestions(
    client, admin_user, a_request, monkeypatch, settings
):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    calls = 0

    def queue(*, args, retry):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OperationalError("synthetic broker failure")
        return generate_suggestions.apply(args=args)

    monkeypatch.setattr("engine.views.generate_suggestions.apply_async", queue)
    client.force_login(admin_user)
    data = {"term": a_request.term_id}
    failed = client.post(reverse("engine:generate"), data, HTTP_HX_REQUEST="true")
    assert b"Return and try again" in failed.content
    a_request.refresh_from_db()
    assert a_request.status == "pending" and not a_request.suggestions.exists()
    retried = client.post(reverse("engine:generate"), data, HTTP_HX_REQUEST="true")
    assert retried.headers["HX-Refresh"] == "true"
    a_request.refresh_from_db()
    assert a_request.status == "suggested" and a_request.suggestions.count() == 2


def own_job(client, term):
    job_id = str(uuid4())
    session = client.session
    session["suggestion_jobs"] = {job_id: term.pk}
    session["active_suggestion_job"] = job_id
    session.save()
    return job_id


@pytest.mark.parametrize("state", ["PENDING", "STARTED", "PROGRESS", "RETRY"])
def test_running_job_polls_with_progress(client, admin_user, term, monkeypatch, state):
    client.force_login(admin_user)
    job_id = own_job(client, term)
    monkeypatch.setattr(
        "engine.views.AsyncResult",
        lambda _: SimpleNamespace(state=state, info={"done": 1, "total": 2}),
    )
    response = client.get(reverse("engine:status", args=[job_id]))
    assert b'hx-trigger="every 1s"' in response.content
    assert "no-store" in response.headers["Cache-Control"]
    if state == "PROGRESS":
        assert b'aria-valuenow="50"' in response.content
        assert b"Processed 1 of 2" in response.content


def test_success_refreshes_the_page_and_clears_the_active_job(
    client, admin_user, term, monkeypatch
):
    client.force_login(admin_user)
    job_id = own_job(client, term)
    monkeypatch.setattr(
        "engine.views.AsyncResult",
        lambda _: SimpleNamespace(state="SUCCESS", result={"generated": 2, "skipped": 1}),
    )
    response = client.get(reverse("engine:status", args=[job_id]), HTTP_HX_REQUEST="true")
    assert response.headers["HX-Refresh"] == "true"
    assert "active_suggestion_job" not in client.session
    home = client.get(reverse("core:home"))
    assert b"Suggestions generated for 2 requests" in home.content
    assert b"1 request has no candidate sections" in home.content


@pytest.mark.parametrize("state", ["FAILURE", "REVOKED"])
def test_failed_job_stops_polling_without_exposing_exceptions(
    client, admin_user, term, monkeypatch, state
):
    client.force_login(admin_user)
    job_id = own_job(client, term)
    monkeypatch.setattr(
        "engine.views.AsyncResult",
        lambda _: SimpleNamespace(state=state, result=ValueError("private traceback")),
    )
    response = client.get(reverse("engine:status", args=[job_id]))
    assert b"Suggestion generation failed" in response.content
    assert b"private traceback" not in response.content
    assert b"hx-get" not in response.content
    assert "active_suggestion_job" not in client.session


def test_admin_cannot_inspect_a_job_from_another_session(client, admin_user, monkeypatch):
    result = Mock()
    monkeypatch.setattr("engine.views.AsyncResult", result)
    client.force_login(admin_user)
    assert client.get(reverse("engine:status", args=[uuid4()])).status_code == 404
    result.assert_not_called()


def test_staff_can_see_ranked_suggestions_but_not_the_generate_button(
    client, staff_user, a_request
):
    generate_suggestions.apply(args=[a_request.term_id]).get()
    client.force_login(staff_user)
    response = client.get(reverse("review:queue"))
    assert b"Requested section" in response.content
    assert b"No time conflict" in response.content
    assert b"Rule scores are ranking hints" in response.content
    home = client.get(reverse("core:home"))
    assert b"Generate suggestions" not in home.content

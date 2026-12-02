from datetime import timedelta
from unittest.mock import Mock

import pytest
from django.urls import reverse
from django.utils import timezone

from workflow import google_intake
from workflow.google_client import GoogleError
from workflow.google_intake_models import GoogleIntakeConnection, GoogleIntakeResponse
from workflow.intake_defaults import default_schema
from workflow.intake_lifecycle import collection_state, save_period, update_custom_window
from workflow.models import Semester
from workflow.setup_forms import IntakePeriodForm
from workflow.setup_models import SemesterSetup
from workflow.tasks import copy_connected_forms

pytestmark = pytest.mark.django_db


@pytest.fixture
def timed(term, sections, admin_user, monkeypatch):
    now = timezone.now()
    Semester.objects.create(
        term=term,
        forms_open=False,
        automate_intake=True,
        opens_at=now + timedelta(hours=1),
        closes_at=now + timedelta(hours=2),
        intake_scheduled_by=admin_user,
    )
    SemesterSetup.objects.create(
        term=term,
        intake_provider="google_app",
        request_types=["capacity"],
        form_schema=default_schema(),
        onboarding_complete=True,
    )
    connection = GoogleIntakeConnection.objects.create(
        term=term,
        deployment_url="https://script.google.com/macros/s/test/exec",
    )

    def configure(connection, *, accepting=None):
        connection.accepting = accepting
        connection.save(update_fields=["accepting"])

    monkeypatch.setattr(google_intake, "configure", configure)
    return connection


@pytest.mark.parametrize(
    ("args", "run_main", "starts"),
    [
        (["runserver", "--noreload"], None, True),
        (["runserver"], "true", True),
        (["runserver"], None, False),
        (["shell"], None, False),
    ],
)
def test_local_intake_worker_starts_once_per_runserver_mode(
    args, run_main, starts, settings, monkeypatch
):
    import sys

    from django.apps import apps

    from workflow import local_intake_runner

    settings.DEBUG = True
    settings.CELERY_TASK_ALWAYS_EAGER = True
    monkeypatch.setattr(sys, "argv", ["manage.py", *args])
    if run_main:
        monkeypatch.setenv("RUN_MAIN", run_main)
    else:
        monkeypatch.delenv("RUN_MAIN", raising=False)
    start = Mock()
    monkeypatch.setattr(local_intake_runner, "start", start)

    apps.get_app_config("workflow").ready()

    assert start.called is starts


def test_window_opens_and_closes_at_boundaries_without_browser(timed):
    semester = timed.term.workflow
    update_custom_window(timed, semester.opens_at - timedelta(seconds=1))
    assert not timed.accepting and not timed.opened_at
    update_custom_window(timed, semester.opens_at)
    assert timed.accepting and semester.forms_open
    assert timed.term.setup.published
    update_custom_window(timed, semester.closes_at)
    assert not timed.accepting and not semester.forms_open
    assert timed.closed_at == semester.closes_at
    update_custom_window(timed, semester.closes_at + timedelta(seconds=1))
    assert timed.closed_at == semester.closes_at


def test_no_copy_while_scheduled_or_open(timed, monkeypatch):
    sync = Mock()
    monkeypatch.setattr(google_intake, "sync", sync)
    copy_connected_forms(scheduled_only=True)
    semester = timed.term.workflow
    semester.opens_at = timezone.now() - timedelta(minutes=1)
    semester.save()
    copy_connected_forms(scheduled_only=True)
    timed.refresh_from_db()
    assert timed.accepting
    sync.assert_not_called()


def test_deadline_closes_then_copies_once_even_after_recent_earlier_sync(timed, monkeypatch):
    now = timezone.now()
    semester = timed.term.workflow
    semester.opens_at = now - timedelta(hours=1)
    semester.closes_at = now - timedelta(seconds=1)
    semester.save()
    timed.accepting = True
    timed.opened_at = semester.opens_at
    timed.last_sync_at = now - timedelta(minutes=1)
    timed.save()

    def sync(connection):
        assert not connection.accepting and connection.closed_at
        connection.last_sync_at = timezone.now()
        connection.save(update_fields=["last_sync_at"])
        return 0, 0

    transport = Mock(side_effect=sync)
    monkeypatch.setattr(google_intake, "sync", transport)
    copy_connected_forms(scheduled_only=True)
    copy_connected_forms(scheduled_only=True)
    assert transport.call_count == 1
    assert collection_state(type(timed.term).objects.get(pk=timed.term_id))["stage"] == "empty"


def test_closed_copies_route_to_schedules_before_unmatched_response_review(timed):
    now = timezone.now()
    semester = timed.term.workflow
    semester.opens_at, semester.closes_at = now - timedelta(hours=2), now - timedelta(hours=1)
    semester.save()
    timed.opened_at, timed.closed_at, timed.last_sync_at = (
        semester.opens_at,
        semester.closes_at,
        now,
    )
    timed.save()
    GoogleIntakeResponse.objects.create(
        connection=timed,
        response_id="example",
        digest="a" * 64,
        payload={"answers": {"student_id": "202500001"}},
        submitted_at=now,
    )
    state = collection_state(timed.term)
    assert state["stage"] == "schedules"
    assert state["responses"] == state["students"] == 1


def test_pause_and_revoked_actor_never_reopen(timed):
    semester = timed.term.workflow
    semester.opens_at = timezone.now() - timedelta(minutes=1)
    semester.intake_paused = True
    semester.save()
    update_custom_window(timed)
    assert not timed.accepting
    semester.intake_paused = False
    actor = semester.intake_scheduled_by
    actor.is_active = False
    actor.save()
    update_custom_window(timed)
    assert not timed.accepting


def test_failed_close_retries_without_copying(timed, monkeypatch):
    semester = timed.term.workflow
    semester.opens_at = timezone.now() - timedelta(hours=2)
    semester.closes_at = timezone.now() - timedelta(hours=1)
    semester.save()
    timed.accepting = True
    timed.save()
    monkeypatch.setattr(google_intake, "configure", Mock(side_effect=GoogleError("Unavailable")))
    sync = Mock()
    monkeypatch.setattr(google_intake, "sync", sync)
    assert copy_connected_forms(scheduled_only=True)["failed"] == 1
    sync.assert_not_called()
    timed.refresh_from_db()
    assert timed.accepting and timed.last_sync_error


def test_period_uses_beirut_time_and_rejects_invalid_window():
    form = IntakePeriodForm({"opens_at": "2090-01-01T09:15", "closes_at": "2090-01-02T10:30"})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["opens_at"].hour == 9
    assert str(form.cleaned_data["opens_at"].tzinfo) == "Asia/Beirut"
    invalid = IntakePeriodForm({"opens_at": "2090-01-02T10:30", "closes_at": "2090-01-01T09:15"})
    assert not invalid.is_valid() and "closes_at" in invalid.errors


def test_dashboard_shows_only_collection_task_and_keeps_downloads(timed, client, admin_user):
    client.force_login(admin_user)
    response = client.get(reverse("workflow:dashboard"), {"term": timed.term_id})
    assert response.status_code == 200
    assert b"Requests open soon" in response.content
    assert b"data-countdown=" in response.content
    for hidden in (
        b"Requests missing",
        b"Sections loaded",
        b"Data checklist",
        b"Google response copies",
        b"Upload registration Excel",
    ):
        assert hidden not in response.content
    assert not response.context["can_generate"]
    status = client.get(reverse("workflow:dashboard"), {"term": timed.term_id, "status": 1})
    assert status.json()["token"] == response.context["collection"]["token"]
    hub = client.get(reverse("workflow:semester_settings_hub", args=[timed.term_id]))
    assert hub.status_code == 200 and b"Download all as ZIP" in hub.content
    assert b"Saved setup" not in hub.content
    dates = client.get(reverse("workflow:collection_dates", args=[timed.term_id]))
    assert dates.status_code == 200 and b"datetime-local" in dates.content


def test_locked_setup_allows_going_back_before_collection_opens(timed, client, admin_user):
    from workflow.models import Audit

    term = timed.term
    Audit.objects.create(term=term, actor=admin_user, action="semester_onboarding_completed")
    url = reverse("workflow:collection_dates", args=[term.pk])
    client.force_login(admin_user)
    dashboard = client.get(reverse("workflow:dashboard"), {"term": term.pk})
    assert b"Go back to request period" in dashboard.content
    assert client.get(url).status_code == 200

    now = timezone.now()
    save_period(term, now - timedelta(seconds=1), now + timedelta(minutes=5), admin_user)
    timed.refresh_from_db()
    assert timed.accepting
    with pytest.raises(GoogleError, match="already set"):
        save_period(term, now + timedelta(hours=1), now + timedelta(hours=2), admin_user)


def test_future_period_saved_and_paused_state_cleared(timed, admin_user):
    semester = timed.term.workflow
    semester.intake_paused = True
    semester.save()
    save_period(timed.term, semester.opens_at, semester.closes_at, admin_user)
    semester.refresh_from_db()
    assert semester.automate_intake and not semester.intake_paused
    assert not timed.accepting


def test_malformed_student_id_does_not_break_dashboard(timed):
    GoogleIntakeResponse.objects.create(
        connection=timed,
        response_id="bad",
        digest="b" * 64,
        payload={"answers": {"student_id": ["bad"]}},
        submitted_at=timezone.now(),
    )
    assert collection_state(timed.term)["students"] == 0


def test_scheduled_collection_blocks_early_schedule_import(timed, admin_user):
    from django.core.exceptions import ValidationError

    from workflow.department_schedules import apply

    with pytest.raises(ValidationError, match="close and responses to sync"):
        apply({}, timed.term, admin_user, timezone.now())
    assert not timed.term.schedule_batches.exists()


def test_manual_close_stays_paused_until_reopened(timed, admin_user):
    semester = timed.term.workflow
    semester.opens_at = timezone.now() - timedelta(minutes=1)
    semester.save()
    update_custom_window(timed)
    google_intake.set_accepting(timed, False, admin_user)
    update_custom_window(timed)
    assert not timed.accepting and semester.intake_paused
    google_intake.set_accepting(timed, True, admin_user)
    assert timed.accepting and not semester.intake_paused


def test_old_sync_cannot_make_closed_responses_ready(timed):
    semester = timed.term.workflow
    semester.opens_at = timezone.now() - timedelta(hours=2)
    semester.closes_at = timezone.now() - timedelta(hours=1)
    semester.save()
    timed.opened_at = semester.opens_at
    timed.closed_at = semester.closes_at
    timed.last_sync_at = timed.closed_at - timedelta(seconds=1)
    timed.save()
    assert collection_state(timed.term)["stage"] == "syncing"
    assert not google_intake.readiness(timed.term)[0]

def test_dashboard_reopens_intake_and_keeps_existing_response_cursor(
    timed, a_request, admin_user, client, monkeypatch
):
    now = timezone.now()
    semester = timed.term.workflow
    starting = now - timedelta(days=1)
    closing = now - timedelta(hours=1)
    semester.opens_at, semester.closes_at = starting, closing
    semester.save(update_fields=["opens_at", "closes_at"])
    timed.opened_at = starting
    timed.closed_at = timed.last_sync_at = closing
    timed.next_row = 7
    timed.save()
    copy = GoogleIntakeResponse.objects.create(
        connection=timed, response_id="prior", digest="a" * 64, submitted_at=starting,
        request=a_request, state="imported", payload={"answers": {}},
    )
    link = timed.responder_url
    client.force_login(admin_user)
    dashboard = reverse("workflow:dashboard") + f"?term={timed.term_id}"
    reopen = reverse("workflow:collection_reopen", args=[timed.term_id])
    assert b"Reopen student form" in client.get(dashboard).content
    page = client.get(reopen)
    assert b"New closing time" in page.content
    assert b'name="opens_at"' not in page.content
    assert b"Choose a future closing time" in client.post(
        reopen, {"closes_at": closing.isoformat()}
    ).content

    deadline = now + timedelta(hours=1)
    response = client.post(reopen, {"closes_at": deadline.isoformat()})
    assert response.url == dashboard
    timed.refresh_from_db()
    semester.refresh_from_db()
    assert timed.accepting and semester.forms_open and not timed.closed_at
    assert timed.responder_url == link and timed.opened_at == semester.opens_at == starting
    assert timed.next_row == 7 and timed.copies.get() == copy
    assert semester.closes_at == deadline
    collecting = client.get(dashboard)
    assert b"Collecting requests" in collecting.content
    assert b"Reopen student form" not in collecting.content
    assert client.post(reopen, {"closes_at": deadline.isoformat()}).status_code == 403

    monkeypatch.setattr(timezone, "now", lambda: deadline + timedelta(minutes=1))
    sync = Mock(return_value=(0, 0))
    monkeypatch.setattr(google_intake, "sync", sync)
    copy_connected_forms(timed.term_id)
    timed.refresh_from_db()
    semester.refresh_from_db()
    assert not timed.accepting and not semester.forms_open
    assert timed.closed_at == deadline
    assert sync.call_args.args[0].next_row == 7


def test_reopen_google_failure_keeps_form_closed(timed, admin_user, client, monkeypatch):
    now = timezone.now()
    semester = timed.term.workflow
    old_close = now - timedelta(minutes=5)
    semester.opens_at = now - timedelta(hours=1)
    semester.closes_at = old_close
    semester.save()
    timed.opened_at, timed.closed_at = semester.opens_at, old_close
    timed.save()
    monkeypatch.setattr(google_intake, "configure", Mock(side_effect=GoogleError("Try again.")))
    client.force_login(admin_user)
    response = client.post(
        reverse("workflow:collection_reopen", args=[timed.term_id]),
        {"closes_at": (now + timedelta(hours=1)).isoformat()},
    )
    assert b"Try again." in response.content
    semester.refresh_from_db()
    timed.refresh_from_db()
    assert not semester.forms_open and not timed.accepting
    assert timed.closed_at == semester.closes_at == old_close

"""Timed collection and the next department task, separate from solver readiness."""

from django.db import transaction
from django.utils import timezone

from core.models import Term

from . import google_intake
from .google_client import GoogleError


def scheduled_open(semester, now=None):
    now = now or timezone.now()
    actor = semester.intake_scheduled_by
    return bool(
        semester.automate_intake
        and not semester.intake_paused
        and semester.opens_at
        and semester.closes_at
        and semester.opens_at <= now < semester.closes_at
        and actor
        and actor.is_active
        and actor.has_perm("core.upload_data")
    )


def update_custom_window(connection, now=None, *, force=False):
    now = now or timezone.now()
    semester = connection.term.workflow
    setup = connection.term.setup
    if not semester.automate_intake or not setup.onboarding_complete:
        return
    if not semester.opens_at or not semester.closes_at:
        return
    opening = (
        scheduled_open(semester, now)
        and not connection.term.plans.exists()
        and connection.term.sections.exists()
        and bool(setup.request_types)
    )
    ended = semester.intake_paused or now >= semester.closes_at
    if force or connection.accepting != opening or (ended and not connection.closed_at):
        google_intake.configure(connection, accepting=opening)
        connection.last_sync_error = ""
        if opening:
            connection.opened_at = connection.opened_at or now
            connection.closed_at = None
            setup.published = True
            setup.save(update_fields=["published"])
        elif ended:
            connection.closed_at = connection.closed_at or min(now, semester.closes_at)
        connection.save(update_fields=["opened_at", "closed_at", "last_sync_error"])
    if semester.forms_open != opening:
        semester.forms_open = opening
        semester.save(update_fields=["forms_open"])


def collection_state(term):
    semester = term.workflow
    setup = getattr(term, "setup", None)
    external = bool(setup and setup.intake_provider in ("google", "google_app"))
    connection = (
        getattr(
            term,
            "google_intake" if setup and setup.intake_provider == "google_app" else "google_form",
            None,
        )
        if external
        else None
    )
    now = timezone.now()
    count = term.requests.count()
    students = term.requests.values("student_id").distinct().count()
    if connection:
        count = max(count, connection.copies.values("response_id").distinct().count())
        # Read the answer object: SQLite's scalar JSON extraction can coerce a
        # numeric-looking string ID to an integer, losing its original type.
        answers = connection.copies.values_list("payload__answers", flat=True)
        ids = {
            answer.get("student_id")
            for answer in answers
            if isinstance(answer, dict)
            and isinstance(answer.get("student_id"), str)
            and answer.get("student_id")
        }
        students = max(students, len(ids))
    deadline = None
    has_schedules = False
    unmatched_student_count = 0
    if setup and setup.form_schema.get("excel_test"):
        from .schedule_training import model_exports_ready

        stage = "ready" if model_exports_ready(term) else "schedule_excel"
    elif not external:
        stage = "collecting" if semester.forms_open else "ready"
    elif not connection or not connection.responder_url:
        stage = "prepare"
    elif semester.automate_intake and semester.opens_at and semester.closes_at:
        if not semester.intake_paused and now < semester.opens_at:
            stage, deadline = "scheduled", semester.opens_at
        elif not semester.intake_paused and now < semester.closes_at:
            stage = (
                "connection_attention"
                if connection.last_sync_error or not scheduled_open(semester)
                else "collecting"
                if connection.accepting
                else "opening"
            )
            deadline = semester.closes_at
        else:
            stage = "closed"
    elif semester.forms_open or connection.accepting:
        stage, deadline = "collecting", semester.closes_at
    elif connection.opened_at:
        stage = "closed"
    else:
        stage = "dates"
    if stage == "closed":
        if connection.last_sync_error:
            stage = "sync_error"
        elif (
            not connection.closed_at
            or not connection.last_sync_at
            or connection.last_sync_at < connection.closed_at
        ):
            stage = "syncing"
        elif not count:
            stage = "empty"
        elif setup.form_schema.get("department_schedules"):
            from .department_schedules import readiness, unmatched_requests

            stage = "ready" if readiness(term)[0] else "schedules"
            if stage == "schedules":
                has_schedules = term.department_schedules.exists()
                if has_schedules:
                    unmatched_student_count = (
                        unmatched_requests(term).values("student_id").distinct().count()
                    )
        else:
            stage = "ready"
        if stage == "ready" and connection.copies.filter(state="copied").exists():
            stage = "responses"
        if stage == "ready" and setup.form_schema.get("department_schedules"):
            from .schedule_training import model_exports_ready

            if not model_exports_ready(term):
                stage = "schedule_excel"
    can_reopen = can_reopen_collection(term, connection)
    token = "|".join(
        str(value)
        for value in (
            stage,
            count,
            students,
            term.requests.count(),
            semester.opens_at,
            semester.closes_at,
            has_schedules,
            unmatched_student_count,
            can_reopen,
        )
    )
    return {
        "stage": stage,
        "deadline": deadline,
        "responses": count,
        "students": students,
        "connection": connection,
        "can_reopen": can_reopen,
        "has_schedules": has_schedules,
        "unmatched_student_count": unmatched_student_count,
        "token": token,
    }


def generation_blocker(term, semester, stage=None):
    setup = getattr(term, "setup", None)
    if setup and not setup.onboarding_complete:
        return "Finish setting up this semester before generating decisions."
    if not setup or (not semester.automate_intake and not setup.form_schema.get("excel_test")):
        return ""
    stage = stage or collection_state(term)["stage"]
    if stage == "ready":
        return ""
    if stage == "schedule_excel":
        return "Create the timetable Excel before generating decisions."
    return "Complete the current Dashboard step before generating decisions."


def can_reopen_collection(term, connection):
    setup = getattr(term, "setup", None)
    return bool(
        setup and setup.onboarding_complete
        and connection and connection.responder_url and connection.closed_at
        and not connection.accepting and not term.workflow.forms_open
        and not term.plans.exists()
    )


@transaction.atomic
def reopen_collection(term, closes_at, actor):
    from .google_forms import set_accepting as set_native_accepting
    from .services import record

    term = Term.objects.select_for_update().get(pk=term.pk)
    state = collection_state(term)
    connection = state["connection"]
    if not state["can_reopen"]:
        raise GoogleError("The student form is not available to reopen.")
    now = timezone.now()
    if closes_at <= now:
        raise GoogleError("Choose a future closing time.")
    if not term.sections.exists() or not term.setup.request_types:
        raise GoogleError("Sync semester courses and confirm request types first.")

    semester = term.workflow
    # Keep the original start so responses awaiting sync remain eligible.
    semester.opens_at = semester.opens_at or connection.opened_at or now
    semester.closes_at = closes_at
    semester.automate_intake = True
    semester.intake_paused = False
    semester.intake_scheduled_by = actor
    semester.save(update_fields=[
        "opens_at", "closes_at", "automate_intake", "intake_paused", "intake_scheduled_by",
    ])
    if term.setup.intake_provider == "google_app":
        update_custom_window(connection, now=now, force=True)
    else:
        set_native_accepting(connection, True, actor, scheduled=True)
        connection.last_sync_error = ""
        connection.save(update_fields=["last_sync_error"])

    record(actor, term, "intake_reopened", closes_at=closes_at.isoformat())


def save_period(term, opens_at, closes_at, actor):
    from .services import setup_locked

    with transaction.atomic():
        term = Term.objects.select_for_update().get(pk=term.pk)
        _claim_period(term, opens_at, closes_at, actor, setup_locked(term))
    if term.setup.intake_provider == "google_app":
        connection = term.google_intake
        try:
            update_custom_window(connection, force=True)
            connection.last_sync_error = ""
            connection.save(update_fields=["last_sync_error"])
        except GoogleError as exc:
            connection.last_sync_error = str(exc)[:300]
            connection.save(update_fields=["last_sync_error"])
            raise
    from .services import record

    record(
        actor,
        term,
        "intake_period_saved",
        opens_at=opens_at.isoformat(),
        closes_at=closes_at.isoformat(),
    )


def can_edit_period(term, locked):
    semester = term.workflow
    if not locked or not (semester.opens_at and semester.closes_at):
        return True
    if not semester.automate_intake or semester.forms_open or timezone.now() >= semester.opens_at:
        return False
    connection = getattr(
        term, "google_intake" if term.setup.intake_provider == "google_app" else "google_form", None
    )
    return not connection or not (connection.accepting or connection.opened_at)


def _claim_period(term, opens_at, closes_at, actor, locked):
    if term.plans.exists():
        raise GoogleError("A semester with a solution cannot start another collection period.")
    if term.setup.intake_provider == "google_app" and not getattr(term, "google_intake", None):
        raise GoogleError("Connect the student form before setting its request period.")
    semester = term.workflow
    if not can_edit_period(term, locked):
        raise GoogleError("The semester request period is already set.")
    semester.opens_at, semester.closes_at = opens_at, closes_at
    semester.automate_intake, semester.intake_paused = True, False
    semester.intake_scheduled_by = actor
    semester.save(
        update_fields=[
            "opens_at",
            "closes_at",
            "automate_intake",
            "intake_paused",
            "intake_scheduled_by",
        ]
    )

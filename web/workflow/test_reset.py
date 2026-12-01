"""Guarded local test reset; semester identity and external sources survive."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from core.models import Section, Term

from . import google_intake
from .google_client import Client, GoogleError
from .google_models import GoogleFormConnection
from .models import Audit, CourseSeatBudget, Semester
from .resis_models import ResisConnection, ResisSnapshot
from .setup_models import SemesterRoom, SemesterSetup

# Any operational/history relation not explicitly listed blocks a fresh reset.
# New related models therefore fail closed rather than silently losing records.
ALLOWED_RELATIONS = {
    "core.Section",
    "workflow.Semester",
    "workflow.CourseSeatBudget",
    "workflow.Audit",
    "workflow.SemesterSetup",
    "workflow.SemesterRoom",
    "workflow.ResisConnection",
    "workflow.ResisSnapshot",
    "workflow.GoogleFormConnection",
    "workflow.GoogleIntakeConnection",
}


def inspect_reset(term, actor, confirm_name, *, archive_intake=False):
    if not settings.DEBUG:
        raise ValidationError("Test resets are disabled outside local development.")
    if not actor.is_active or not actor.has_perm("core.upload_data"):
        raise ValidationError("A department administrator must run a test reset.")
    if confirm_name != term.name:
        raise ValidationError("The confirmation must exactly match the selected semester name.")
    for relation in term._meta.related_objects:
        if relation.related_model._meta.label in ALLOWED_RELATIONS:
            continue
        if relation.related_model.objects.filter(**{relation.field.name: term}).exists():
            label = relation.related_model._meta.verbose_name
            raise ValidationError(f"Reset refused: this semester contains {label}.")
    for relation in Section._meta.related_objects:
        if relation.related_model._meta.label in {
            "workflow.Meeting",
            "workflow.SeatHeadroom",
            "workflow.SectionRestriction",
        }:
            continue
        if relation.related_model.objects.filter(
            **{relation.field.name + "__in": term.sections.all()}
        ).exists():
            raise ValidationError("Reset refused: section records are referenced by student data.")
    setup = SemesterSetup.objects.get(term=term)
    semester = Semester.objects.get(term=term)
    if semester.forms_open:
        raise ValidationError("Close the student request form before restarting test setup.")
    native = GoogleFormConnection.objects.filter(term=term).select_related("account").first()
    custom = getattr(term, "google_intake", None)
    for connection in (native, custom):
        if connection and (
            connection.accepting or (connection.copies.exists() and not archive_intake)
        ):
            raise ValidationError("Reset refused: intake is open or saved student responses exist.")
    if custom and custom.deployment_url:
        # Always check from the first ledger row, rather than trusting a saved
        # cursor or an empty local copy table. Keep deployment and pairing intact.
        try:
            remote = google_intake.bridge(custom, "responses", {"row": 2})
            records = remote.get("records")
            archived = (
                archive_intake
                and isinstance(records, list)
                and bool(records)
                and remote.get("more") is False
                and all(
                    custom.copies.filter(
                        response_id=row.get("id"), digest=google_intake.digest(row)
                    ).exists()
                    for row in records
                    if isinstance(row, dict)
                )
                and all(isinstance(row, dict) for row in records)
                and isinstance(remote.get("next_row"), int)
                and remote["next_row"] <= custom.next_row
            )
            if (records or remote.get("more")) and not archived:
                raise ValidationError("Reset refused: Google has original student responses.")
            if not archived and (
                remote.get("records") != []
                or remote.get("next_row") != 2
                or remote.get("more") is not False
            ):
                raise ValidationError(
                    "Google ledger could not be verified; no test data was cleared."
                )
        except GoogleError as exc:
            raise ValidationError("Google could not be checked; no test data was cleared.") from exc
    if native and native.form_id:
        if not native.account:
            raise ValidationError("Reconnect Google so its original responses can be checked.")
        try:
            client = Client(native.account)
            remote = client.get(native.form_id)
            state = remote.get("publishSettings", {}).get("publishState")
            # Forms' protobuf JSON omits false boolean values. Missing settings
            # still fail closed; an existing state with no acceptance flag is closed.
            if not isinstance(state, dict) or state.get("isAcceptingResponses", False) is not False:
                raise ValidationError("Close the original Google Form before restarting setup.")
            if client.page(native.form_id, size=1).get("responses"):
                raise ValidationError("Reset refused: Google has original student responses.")
        except GoogleError as exc:
            raise ValidationError("Google could not be checked; no test data was cleared.") from exc
    return setup, semester


@transaction.atomic
def restart_empty_setup(
    term_id, actor, confirm_name, *, reset_form=False, archive_intake=False, recreate=False
):
    term = Term.objects.select_for_update().get(pk=term_id)
    setup, semester = inspect_reset(term, actor, confirm_name, archive_intake=archive_intake)
    if archive_intake:
        for connection in (
            getattr(term, "google_form", None),
            getattr(term, "google_intake", None),
        ):
            if connection:
                connection.copies.all().delete()
    # Keep the term PK/code and RESIS credential. Headroom source observations
    # survive via SET_NULL; receive() reattaches them on the next catalog sync.
    term.sections.all().delete()
    ResisSnapshot.objects.filter(term=term).delete()
    ResisConnection.objects.filter(term=term).update(
        last_received=None, last_error="", sync_requested=False
    )
    SemesterRoom.objects.filter(term=term).delete()
    CourseSeatBudget.objects.filter(term=term).delete()
    semester.opens_at = semester.closes_at = semester.registration_deadline = None
    semester.enrollment_complete = semester.resource_reviewed = False
    semester.evidence = ""
    semester.automate_intake = semester.intake_paused = False
    semester.intake_scheduled_by = None
    semester.save()
    setup.published = setup.onboarding_complete = False
    if reset_form:
        from core.models import Request

        from .intake_defaults import default_schema

        setup.form_title = "Course request"
        setup.instructions = ""
        setup.form_schema = default_schema()
        setup.request_types = list(Request.ErrorType.values)
        setup.preset = None
        setup.save(
            update_fields=["form_title", "instructions", "form_schema", "request_types", "preset"]
        )
    setup.save(update_fields=["published", "onboarding_complete"])
    if recreate:
        setup.form_schema = {**setup.form_schema, "test_recreate_pending": True}
        setup.save(update_fields=["form_schema"])
        term.is_active = False
        term.save(update_fields=["is_active"])
    GoogleFormConnection.objects.filter(term=term).update(definition_digest="")
    # Reusing the deployment must still require preparing/sending the new form.
    from .google_intake_models import GoogleIntakeConnection

    updates = dict(definition_digest="", opened_at=None, last_sync_at=None, last_sync_error="")
    if not archive_intake:
        updates["next_row"] = 2
    GoogleIntakeConnection.objects.filter(term=term).update(**updates)
    if recreate:
        Audit.objects.filter(term=term).delete()
    else:
        Audit.objects.create(term=term, actor=actor, action="test_setup_restarted")
    return term

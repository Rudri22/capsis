"""Staff-only preview, deployment package and controls for custom Google intake."""

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from accounts.decorators import permission_needed
from core.models import Term

from . import google_intake as intake
from . import services
from .google_client import GoogleError
from .google_intake_models import GoogleIntakeConnection
from .intake_editor import editor
from .semester_progress import form_is_ready
from .setup_views import guard


def preview(request, pk):
    return editor(request, pk=pk, visual=True)


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request, pk):
    term = get_object_or_404(Term, pk=pk)
    setup = guard(term)
    locked = services.setup_locked(term)
    if (
        locked
        and request.method == "POST"
        and request.POST.get("action") in {"bundle", "connect", "configure"}
    ):
        raise PermissionDenied("Semester setup is complete and locked.")
    connection, _ = GoogleIntakeConnection.objects.get_or_create(term=term)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action in ("open", "close", "sync") and not setup.onboarding_complete:
                raise GoogleError("Finish semester setup before managing student intake.")
            if action == "bundle":
                response = HttpResponse(intake.bundle(term), content_type="application/zip")
                response["Content-Disposition"] = (
                    f'attachment; filename="CAP-SIS-student-form-{term.code}.zip"'
                )
                return response
            if action == "connect":
                if term.workflow.forms_open:
                    raise GoogleError("Close intake before changing its deployment.")
                proposed = intake.validate_url(request.POST.get("deployment_url", "").strip())
                if connection.deployment_url and proposed != connection.deployment_url:
                    raise GoogleError(
                        "Update the existing Apps Script deployment to preserve its ledger and URL."
                    )
                native = getattr(term, "google_form", None)
                if native and native.accepting:
                    raise GoogleError("Close the existing Google Form before switching intake.")
                connection.deployment_url = proposed
                intake.configure(connection, accepting=False)
                connection.save(update_fields=["deployment_url"])
                # Switching is explicit and follows a successful signed Google handshake.
                setup.intake_provider = "google_app"
                setup.save(update_fields=["intake_provider"])
                messages.success(
                    request,
                    "Connected. The Google-hosted student form is closed until you open intake.",
                )
            elif action == "configure":
                intake.configure(connection)
                messages.success(request, "Saved questions and semester courses sent to Google.")
            elif action in ("open", "close"):
                if setup.intake_provider != "google_app":
                    raise GoogleError("Connect this semester's custom Google form first.")
                intake.set_accepting(connection, action == "open", request.user)
                messages.success(
                    request, "Student form opened." if action == "open" else "Student form closed."
                )
            elif action == "sync":
                if connection.accepting:
                    raise GoogleError("Close intake before copying student responses.")
                copied, loaded = intake.sync(connection)
                messages.success(
                    request, f"{copied} new source copies; {loaded} new requests loaded."
                )
            elif action in ("retry", "retain"):
                from .google_forms import load_copy
                from .google_intake_models import GoogleIntakeResponse

                copy = get_object_or_404(connection.copies, pk=request.POST.get("copy"))
                if action == "retain" and copy.state == "copied":
                    from .services import record

                    copy.state = "reviewed"
                    copy.save(update_fields=["state"])
                    record(request.user, term, "custom_google_source_retained", copy=copy.pk)
                elif action == "retry":
                    from .department_schedules import identity_for

                    load_copy(
                        copy,
                        response_model=GoogleIntakeResponse,
                        answer_parser=intake.parse_copy,
                        identity_resolver=identity_for,
                    )
                messages.success(request, "Source copy checked. Review its status below.")
            else:
                raise GoogleError("Choose a form action.")
        except GoogleError as exc:
            messages.error(request, str(exc))
        return redirect("workflow:google_intake", pk=pk)
    return render(
        request,
        "workflow/google_intake.html",
        {
            "term": term,
            "connection": connection,
            "manage_intake": setup.onboarding_complete,
            "setup_locked": locked,
            "show_next_step": (
                not setup.onboarding_complete
                and setup.intake_provider == "google_app"
                and form_is_ready(term, setup, connection)
            ),
            "copies": connection.copies.select_related("request")[:100],
        },
    )

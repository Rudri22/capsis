from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import permission_needed
from core.models import Term

from . import services
from .google_client import GoogleError
from .intake_lifecycle import can_edit_period, collection_state, reopen_collection, save_period
from .schedule_training import saved_training_rows, workbook_bytes
from .setup_forms import IntakePeriodForm, ReopenIntakeForm
from .setup_views import guard


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def dates(request, pk, *, reopen=False):
    term = get_object_or_404(Term, pk=pk)
    guard(term)
    editable = (
        collection_state(term)["can_reopen"] if reopen
        else can_edit_period(term, services.setup_locked(term))
    )
    if not editable:
        if request.method == "POST":
            if reopen:
                raise PermissionDenied("The student form is not available to reopen.")
            raise PermissionDenied("The semester request period is already set.")
        return redirect("workflow:semester_settings_hub", pk=pk)
    if reopen:
        form = ReopenIntakeForm(request.POST or None)
    else:
        form = IntakePeriodForm(
            request.POST or None,
            initial={
                "opens_at": term.workflow.opens_at,
                "closes_at": term.workflow.closes_at,
            },
        )
    if request.method == "POST" and form.is_valid():
        try:
            if reopen:
                reopen_collection(term, form.cleaned_data["closes_at"], request.user)
                messages.success(request, "Student form reopened. Existing responses are kept.")
            else:
                save_period(
                    term,
                    form.cleaned_data["opens_at"],
                    form.cleaned_data["closes_at"],
                    request.user,
                )
                messages.success(
                    request, "Collection dates saved. The form opens and closes automatically."
                )
            return redirect(reverse("workflow:dashboard") + f"?term={term.pk}")
        except (GoogleError, ValidationError) as exc:
            form.add_error(None, str(exc))
    return render(
        request, "workflow/collection_dates.html", {"term": term, "form": form, "reopen": reopen}
    )


def spreadsheet_sources(term):
    return {
        "rooms": (
            "Room limits",
            ("room", "capacity", "status"),
            term.setup_rooms.order_by("room").values_list("room", "capacity", "status"),
        ),
        "student-requests": (
            "Student requests",
            ("student_code", "course", "requested_crn", "request_type"),
            term.requests.order_by("course__code", "pk").values_list(
                "student__pseudonym", "course__code", "requested_section__crn", "error_type"
            ),
        ),
        "student-timetable": ("Student timetable", (), None),
    }


def spreadsheet_bytes(term, source):
    name, headers, rows = source
    if rows is None:
        timetable, _ = saved_training_rows(term)
        if not timetable:
            raise ValidationError("No student timetables are available to export.")
        return workbook_bytes(timetable)
    if not rows:
        raise ValidationError(f"No records have been saved for {name.lower()}.")
    return workbook_bytes(rows, headers=headers, title=name)


@permission_needed("core.upload_data")
@require_GET
@never_cache
def settings(request, pk):
    term = get_object_or_404(Term, pk=pk)
    guard(term)
    files = []
    if request.user.has_perm("core.view_request"):
        files = [
            {
                "key": key,
                "name": name,
                "available": rows.exists()
                if rows is not None
                else term.department_schedules.exists(),
            }
            for key, (name, _, rows) in spreadsheet_sources(term).items()
        ]
    return render(
        request, "workflow/semester_settings_hub.html", {"term": term, "spreadsheet_files": files}
    )


@permission_needed("core.upload_data")
@permission_needed("core.view_request")
@require_GET
@never_cache
def spreadsheets(request, pk):
    term = get_object_or_404(Term, pk=pk)
    guard(term)
    sources = spreadsheet_sources(term)
    key = request.GET.get("file")
    if key is not None:
        if key not in sources:
            raise Http404
        source = sources[key]
        try:
            raw = spreadsheet_bytes(term, source)
        except ValidationError as exc:
            messages.warning(request, " ".join(exc.messages))
            return redirect("workflow:semester_settings_hub", pk=term.pk)
        return FileResponse(
            BytesIO(raw),
            as_attachment=True,
            filename=f"{source[0]} {term.code}.xlsx",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    contents = [
        f"Saved semester spreadsheets for {term.name}.",
        "Generated from saved CAP-SIS records. These are exports of the current data.",
        "Student identifiers are exported as CAP-SIS codes.",
    ]
    output = BytesIO()
    folder = f"CAP-SIS-{term.code}"
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for source in sources.values():
            name = source[0]
            try:
                raw = spreadsheet_bytes(term, source)
            except ValidationError as exc:
                contents.append(f"{name} was omitted. " + " ".join(exc.messages))
            else:
                archive.writestr(f"{folder}/{name}.xlsx", raw)
        archive.writestr(f"{folder}/About this download.txt", "\n".join(contents) + "\n")
    output.seek(0)
    return FileResponse(
        output, as_attachment=True, filename=f"CAP-SIS-semester-spreadsheets-{term.code}.zip"
    )

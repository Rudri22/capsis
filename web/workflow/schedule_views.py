"""Validate department registrations before confirming a semester-specific import."""

import csv
import io
import json
import secrets

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import permission_needed
from core.models import Term

from . import department_schedules as schedules
from .setup_forms import BeirutDateTimeField
from .setup_views import guard


class ScheduleUploadForm(forms.Form):
    file = forms.FileField(label="Department registration export (.xlsx or .csv)")


class StudentLookupForm(forms.Form):
    student_id = forms.RegexField(
        regex=r"^[0-9]{9}$",
        label="Student ID",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": 9}),
    )


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request, pk):
    term = get_object_or_404(Term, pk=pk)
    guard(term)
    form = ScheduleUploadForm(
        request.POST if request.POST.get("action") == "preview" else None, request.FILES or None
    )
    lookup = StudentLookupForm(request.POST if request.POST.get("action") == "lookup" else None)
    student_schedule = None
    if request.method == "GET" and request.GET.get("schedule"):
        try:
            schedule_id = forms.IntegerField(min_value=1).clean(request.GET["schedule"])
        except ValidationError as exc:
            raise Http404("Schedule not found.") from exc
        student_schedule = get_object_or_404(
            term.department_schedules.select_related("batch__snapshot"),
            pk=schedule_id,
        )
    key = f"department-schedule-preview-{pk}"
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "preview" and form.is_valid():
                uploaded = form.cleaned_data["file"]
                report = schedules.preview(
                    uploaded.read(schedules.MAX_BYTES + 1), uploaded.name, term
                )
                report.update(token=secrets.token_urlsafe(24))
                request.session[key] = report
            elif action == "confirm":
                report = request.session.get(key)
                if not report or not secrets.compare_digest(
                    str(request.POST.get("token", "")), report["token"]
                ):
                    raise ValidationError("Validate the file again before confirming.")
                batch, created = schedules.apply(
                    report,
                    term,
                    request.user,
                    BeirutDateTimeField().clean(request.POST.get("captured_at")),
                    no_fixed_crns=[r["crn"] for r in report.get("timing_reviews", [])]
                    if request.POST.get("confirm_no_fixed") == "yes"
                    else [],
                )
                del request.session[key]
                # Retry preserved Google copies now that their student schedules exist.
                connection = getattr(term, "google_intake", None)
                if connection:
                    from .google_forms import load_copy
                    from .google_intake import parse_copy
                    from .google_intake_models import GoogleIntakeResponse

                    for copy in connection.copies.filter(state="copied"):
                        load_copy(
                            copy,
                            response_model=GoogleIntakeResponse,
                            answer_parser=parse_copy,
                            identity_resolver=schedules.identity_for,
                        )
                native = getattr(term, "google_form", None)
                if native:
                    from .google_forms import load_copy

                    for copy in native.copies.filter(state="copied"):
                        load_copy(copy)
                messages.success(
                    request,
                    f"{batch.stats['students']} student schedules "
                    f"{'imported' if created else 'already imported'}. "
                    "Requests matched by student ID.",
                )
                return redirect("workflow:department_schedules", pk=pk)
            elif action == "lookup" and lookup.is_valid():
                student_schedule = (
                    term.department_schedules.filter(
                        student_key=schedules.student_key(lookup.cleaned_data["student_id"])
                    )
                    .select_related("batch__snapshot")
                    .first()
                )
                if not student_schedule:
                    messages.info(
                        request, "No imported schedule for this student in the selected semester."
                    )
            elif action not in {"preview", "confirm", "lookup"}:
                raise ValidationError("Choose an import action.")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
    report = request.session.get(key)
    ready, detail = schedules.readiness(term)
    sections = schedules.resolved_sections(student_schedule) if student_schedule else []
    return render(
        request,
        "workflow/department_schedules.html",
        {
            "term": term,
            "form": form,
            "preview": report,
            "ready": ready,
            "detail": detail,
            "batches": term.schedule_batches.order_by("-pk")[:10],
            "open": term.workflow.forms_open,
            "lookup": lookup,
            "student_sections": sections,
            "schedule_options": term.department_schedules.select_related("student").order_by("pk"),
            "selected_schedule": student_schedule,
            "timetable": [
                {
                    "course": s.course.code,
                    "section": s.number,
                    "crn": s.crn,
                    "no_fixed_time": s.no_fixed_time,
                    "meetings": [
                        {"days": m.days, "start": m.start_minute, "end": m.end_minute}
                        for m in s.meetings.all()
                    ],
                }
                for s in sections
            ],
            "has_student_schedule": student_schedule is not None,
        },
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def template(request, pk):
    term = get_object_or_404(Term, pk=pk)
    out = io.StringIO()
    csv.writer(out).writerow(["TERM_CODE", "ID", "CRN", "MAJR_CODE1", "CLAS_CODE"])
    response = HttpResponse(out.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="student-schedules-{term.code}.csv"'
    return response


@permission_needed("core.upload_data")
@require_POST
@never_cache
def training_export(request, pk):
    from .schedule_training import training_rows, workbook_bytes

    term = get_object_or_404(Term, pk=pk)
    form = ScheduleUploadForm(request.POST, request.FILES)
    try:
        if not form.is_valid():
            raise ValidationError("Choose the original imported department file.")
        uploaded = form.cleaned_data["file"]
        rows = training_rows(uploaded.read(schedules.MAX_BYTES + 1), uploaded.name, term)
        response = HttpResponse(
            workbook_bytes(rows),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = (
            f'attachment; filename="Student schedule {term.code}.xlsx"'
        )
        response["Cache-Control"] = "no-store, private"
        return response
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("workflow:department_schedules", pk=pk)


@permission_needed("core.upload_data")
@require_GET
@never_cache
def export(request, pk):
    term = get_object_or_404(Term, pk=pk)
    output = []
    core = {s.crn: s for s in term.sections.select_related("course")}
    catalogs = {}
    for schedule in (
        term.department_schedules.select_related("student")
        .prefetch_related("batch__snapshot")
        .order_by("student_key")
    ):
        snapshot = schedule.batch.snapshot
        if snapshot.pk not in catalogs:
            catalogs[snapshot.pk] = {s["crn"]: s for s in snapshot.courses}
        output.append(
            {
                "term_code": term.code,
                "student": schedule.student.pseudonym
                if schedule.student
                else "S-" + schedule.student_key[:16],
                "captured_at": schedule.batch.captured_at.isoformat(),
                "resis_digest": schedule.batch.snapshot.digest,
                "registrations": [
                    {
                        "crn": s.crn,
                        "course": s.course.code,
                        "section": s.number,
                        "no_fixed_time": s.no_fixed_time,
                        "meetings": [
                            {
                                "days": m.days,
                                "start_minute": m.start_minute,
                                "end_minute": m.end_minute,
                            }
                            for m in s.meetings.all()
                        ],
                    }
                    for s in schedules.resolved_sections(schedule, catalogs[snapshot.pk], core)
                ],
            }
        )
    response = HttpResponse(json.dumps(output), content_type="application/json")
    response["Content-Disposition"] = (
        f'attachment; filename="resolved-student-schedules-{term.code}.json"'
    )
    return response

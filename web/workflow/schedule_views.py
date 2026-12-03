"""Validate department registrations before confirming a semester-specific import."""

import csv
import hashlib
import io
import json
import secrets
from itertools import groupby

from django import forms
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from accounts.decorators import permission_needed
from core.models import Term

from . import department_schedules as schedules
from .models import Audit
from .services import replay_review_available
from .setup_forms import BeirutDateTimeField
from .setup_views import guard


class ScheduleUploadForm(forms.Form):
    file = forms.FileField(label="Department registration export (.xlsx or .csv)")

    def __init__(self, *args, allow_demo=False, **kwargs):
        super().__init__(*args, **kwargs)
        if allow_demo:
            self.fields["reconstructed"] = forms.BooleanField(
                required=False, label="Use these registrations as a reconstructed demo timetable"
            )


def requested_student(request, term):
    value = request.GET.get("request")
    if value is None:
        return None
    if not value.isascii() or not value.isdecimal() or len(value) > 18:
        raise Http404
    return get_object_or_404(term.requests.select_related("student", "course"), pk=value)


def validate_individual(report, term, target):
    if report["issue_count"]:
        return
    keys = {
        key
        for key, students in schedules.request_schedule_links(term).items()
        if students == {target.student_id}
    }
    archive_key = schedules.replay_identity_keys(term).get(target.student.pseudonym)
    if archive_key:
        keys.add(archive_key)
    if len(report["records"]) != 1 or report["records"][0]["key"] not in keys:
        raise ValidationError("Use the verified university ID for the selected student only.")


class StudentLookupForm(forms.Form):
    student_id = forms.RegexField(
        regex=r"^[0-9]{9}$",
        label="Student ID",
        widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": 9}),
    )


def source_cache_key(pk):
    return f"department-schedule-source-{pk}"


def cached_source(request, pk):
    token = request.session.get(source_cache_key(pk))
    source = cache.get(token) if token else None
    if source and source["term"] == pk and source["actor"] == request.user.pk:
        return source
    return None


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request, pk):
    term = get_object_or_404(Term, pk=pk)
    guard(term)
    target = requested_student(request, term)
    allow_demo = bool(
        target
        and replay_review_available(term)
        and target.student.pseudonym in schedules.replay_identity_keys(term)
    )
    form = ScheduleUploadForm(
        request.POST if request.POST.get("action") == "preview" else None,
        request.FILES or None,
        allow_demo=allow_demo,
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
    if target:
        key += f"-request-{target.pk}"
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "preview" and form.is_valid():
                uploaded = form.cleaned_data["file"]
                raw = uploaded.read(schedules.MAX_BYTES + 1)
                report = schedules.preview(raw, uploaded.name, term)
                if target:
                    request.session.pop(key, None)
                    validate_individual(report, term, target)
                    report["individual_demo"] = form.cleaned_data.get("reconstructed", False)
                report.update(token=secrets.token_urlsafe(24))
                request.session[key] = report
                # Raw IDs stay out of normalized rows and session data. Keep the
                # source briefly in the server cache for the next export step.
                old_token = request.session.get(source_cache_key(pk))
                if old_token:
                    cache.delete(old_token)
                token = "schedule-source-" + secrets.token_urlsafe(32)
                cache.set(
                    token,
                    {"raw": raw, "name": uploaded.name, "term": pk, "actor": request.user.pk},
                    timeout=1800,
                )
                request.session[source_cache_key(pk)] = token
            elif action == "confirm":
                report = request.session.get(key)
                if not report or not secrets.compare_digest(
                    str(request.POST.get("token", "")), report["token"]
                ):
                    raise ValidationError("Validate the file again before confirming.")
                captured_at = BeirutDateTimeField().clean(request.POST.get("captured_at"))
                with transaction.atomic():
                    if target:
                        term = Term.objects.select_for_update().get(pk=term.pk)
                        validate_individual(report, term, target)
                        reconstructed = (
                            request.POST.get(
                                "reconstructed", "on" if report.get("individual_demo") else ""
                            )
                            == "on"
                        )
                        if reconstructed:
                            if not allow_demo:
                                raise ValidationError("This request cannot use demo schedules.")
                            Audit.objects.get_or_create(
                                term=term,
                                action="historical_demo_registrations",
                                data={"sha256": report["digest"]},
                                defaults={"actor": request.user},
                            )
                        elif (
                            target.student.pseudonym in schedules.replay_identity_keys(term)
                            and target.student_id
                            not in schedules.eligible_replay_schedule_links(
                                term, captured_at
                            ).values()
                        ):
                            raise ValidationError(
                                "Use a verified pre-decision export or select reconstructed "
                                "demo below."
                            )
                    batch, created = schedules.apply(
                        report,
                        term,
                        request.user,
                        captured_at,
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
                    f"{'imported' if created else 'already imported'}.",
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
    batches = term.schedule_batches.order_by("-pk")[:10]
    has_import = term.department_schedules.exists()
    if (
        student_schedule is not None
        or request.GET.get("view") == "timetables"
        or request.POST.get("action") == "lookup"
    ):
        stage = "timetables"
    elif (request.method == "GET" and request.GET.get("replace") == "1") or form.errors:
        stage = "upload"
    elif report:
        stage = "review"
    else:
        stage = "export" if has_import and not target else "upload"
    if term.workflow.automate_intake:
        from .intake_lifecycle import collection_state

        if collection_state(term)["stage"] not in (
            "schedules",
            "responses",
            "ready",
            "empty",
            "schedule_excel",
        ):
            stage = "waiting"
    sections = schedules.resolved_sections(student_schedule) if student_schedule else []
    from .schedule_training import model_exports_ready

    unmatched = {}
    replay_identity_status = {}
    replay_ids_found_in_upload = 0
    reconstructed = schedules.reconstructed_schedules(term)
    reconstructed_requests = term.requests.filter(student__pseudonym__in=reconstructed).count()
    if stage == "export" and not ready:
        affected = (
            schedules.unmatched_requests(term)
            .exclude(student__pseudonym__in=reconstructed)
            .select_related("student", "course", "submission")
        )
        unmatched = {
            pseudonym: list(rows)
            for pseudonym, rows in groupby(
                affected.order_by("student__pseudonym", "course__code"),
                key=lambda row: row.student.pseudonym,
            )
        }
        replay_identity_status, replay_ids_found_in_upload = schedules.replay_identity_coverage(
            term
        )
    return render(
        request,
        "workflow/department_schedules.html",
        {
            "term": term,
            "form": form,
            "individual_request": target,
            "allow_individual_demo": allow_demo,
            "preview": report,
            "match_preview": (
                schedules.schedule_match_preview(term, report)
                if stage == "review" and not report["issue_count"]
                else None
            ),
            "ready": ready,
            "detail": detail,
            "batches": batches,
            "schedule_stage": stage,
            "has_import": has_import,
            "unmatched_schedules": unmatched,
            "reconstructed_student_count": len(reconstructed),
            "reconstructed_request_count": reconstructed_requests,
            "requests_missing_schedule": sum(len(rows) for rows in unmatched.values()),
            "replay_identity_count": len(replay_identity_status),
            "replay_ids_found_in_upload": replay_ids_found_in_upload,
            "replay_ids_missing_from_upload": (
                len(replay_identity_status) - replay_ids_found_in_upload
            ),
            "has_unmatched_replay": any(
                answer.get("id") == "replay_source"
                for rows in unmatched.values()
                for row in rows
                for answer in getattr(getattr(row, "submission", None), "answers", [])
            ),
            "model_excel_created": model_exports_ready(term),
            "replay_review_available": replay_review_available(term),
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
    target = requested_student(request, term)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["TERM_CODE", "ID", "CRN", "MAJR_CODE1", "CLAS_CODE"])
    if target:
        writer.writerow([term.code, "", "", "", ""])
    response = HttpResponse(out.getvalue(), content_type="text/csv")
    name = (
        f"student-schedule-{term.code}-{target.pk}" if target else f"student-schedules-{term.code}"
    )
    response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
    return response


@permission_needed("core.upload_data")
@require_POST
@never_cache
def training_export(request, pk):
    from .schedule_training import saved_training_rows, training_rows, workbook_bytes

    term = get_object_or_404(Term, pk=pk)
    pseudonymous = request.POST.get("identity") == "pseudonym"
    try:
        if pseudonymous and not request.FILES:
            rows, registrations_by_batch = saved_training_rows(term)
        else:
            form = ScheduleUploadForm(request.POST, request.FILES)
            if request.FILES:
                if not form.is_valid():
                    raise ValidationError("Choose the original imported department file.")
                uploaded = form.cleaned_data["file"]
                raw, name = uploaded.read(schedules.MAX_BYTES + 1), uploaded.name
            else:
                source = cached_source(request, pk)
                if not source:
                    raise ValidationError(
                        "The temporary source copy expired. Use the model Excel download "
                        "to export the saved schedules."
                    )
                raw, name = source["raw"], source["name"]
            rows = training_rows(raw, name, term, pseudonymous=pseudonymous)
            batch = term.schedule_batches.get(
                digest=hashlib.sha256(raw).hexdigest(), snapshot=term.resis_snapshots.first()
            )
            registrations_by_batch = {
                batch.pk: (batch.snapshot_id, len({(row[0], row[4]) for row in rows if row[4]}))
            }
        response = HttpResponse(
            workbook_bytes(rows),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = (
            f'attachment; filename="Student schedule {term.code}'
            f'{" - model" if pseudonymous else ""}.xlsx"'
        )
        response["Cache-Control"] = "no-store, private"
        from .services import record

        for batch_id, (snapshot_id, registrations) in registrations_by_batch.items():
            record(
                request.user,
                term,
                "schedule_model_exported",
                batch=batch_id,
                snapshot=snapshot_id,
                registrations=registrations,
                pseudonymous=pseudonymous,
            )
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

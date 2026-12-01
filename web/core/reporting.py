"""Term-scoped dashboard aggregates and permission-checked, audited downloads."""

import csv
import io

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Prefetch
from django.db.models.functions import TruncDate
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from openpyxl import Workbook

from accounts.decorators import permission_needed

from .models import Decision, Request, Term
from .reporting_models import ExportLog

EXPORT_COLUMNS = (
    "request_id",
    "term",
    "course",
    "pseudonym",
    "major",
    "class",
    "status",
    "error_type",
    "requested_crn",
    "granted_crn",
    "granted_section",
    "submitted_at",
    "decision_action",
    "decision_actor",
    "decision_at",
    "decision_reason",
)


def selected_term(value):
    if not value or not value.isascii() or not value.isdecimal() or len(value) > 18:
        raise Http404("Unknown term")
    return get_object_or_404(Term, pk=value)


@login_required
@require_GET
@never_cache
def overview(request):
    from workflow.setup_models import SemesterSetup

    visible_terms = Term.objects.exclude(
        pk__in=SemesterSetup.objects.filter(form_schema__test_recreate_pending=True).values(
            "term_id"
        )
    )
    if not request.user.has_perm("core.view_request"):
        from workflow.models import StudentAccess
        from workflow.setup_models import SemesterStudent

        if not StudentAccess.objects.filter(user=request.user).exists():
            raise PermissionDenied
        return render(
            request,
            "workflow/student_semesters.html",
            {
                "roster": SemesterStudent.objects.filter(
                    access__user=request.user, term__setup__isnull=False
                ).select_related("term"),
                "semester_selection": True,
            },
        )
    value = request.GET.get("term")
    if not value:
        return render(
            request,
            "core/select_semester.html",
            {
                "terms": visible_terms.order_by("-code"),
                "semester_selection": True,
            },
        )
    term = selected_term(value)
    rows = Request.objects.filter(term=term) if term else Request.objects.none()
    statuses = dict(Request.Status.choices)
    counts = dict(rows.values_list("status").annotate(count=Count("pk")))
    courses = list(rows.values("course__code").annotate(count=Count("pk")).order_by("course__code"))
    errors = list(rows.values("error_type").annotate(count=Count("pk")).order_by("error_type"))
    daily = list(
        rows.filter(submitted_at__isnull=False)
        .annotate(day=TruncDate("submitted_at"))
        .values("day", "status")
        .annotate(count=Count("pk"))
        .order_by("day", "status")
    )
    dates = sorted({str(row["day"]) for row in daily})
    totals = {(str(row["day"]), row["status"]): row["count"] for row in daily}
    chart_data = {
        "courses": {
            "labels": [r["course__code"] for r in courses],
            "values": [r["count"] for r in courses],
        },
        "errors": {
            "labels": [
                dict(Request.ErrorType.choices).get(r["error_type"], r["error_type"])
                for r in errors
            ],
            "values": [r["count"] for r in errors],
        },
        "status": {
            "labels": dates,
            "series": [
                {"label": label, "values": [totals.get((day, code), 0) for day in dates]}
                for code, label in statuses.items()
            ],
        },
    }
    return render(
        request,
        "core/home.html",
        {
            "term": term,
            "terms": visible_terms,
            "total": sum(counts.values()),
            "pending": counts.get("pending", 0) + counts.get("suggested", 0),
            "approved": counts.get("approved", 0) + counts.get("revised", 0),
            "rejected": counts.get("rejected", 0),
            "job_id": request.session.get("active_suggestion_job"),
            "chart_data": chart_data,
            "course_counts": courses,
            "error_counts": errors,
            "daily_counts": daily,
        },
    )


def export_row(row):
    decision = row.export_decisions[0] if row.export_decisions else None
    return (
        row.pk,
        row.term.code,
        row.course.code,
        row.student.pseudonym,
        row.student.major,
        row.student.class_code,
        row.status,
        row.error_type,
        row.requested_section.crn if row.requested_section else "",
        row.granted_section.crn if row.granted_section else "",
        row.granted_section.number if row.granted_section else "",
        row.submitted_at.isoformat() if row.submitted_at else "",
        decision.action if decision else "",
        decision.actor.get_username() if decision else "",
        decision.created_at.isoformat() if decision else "",
        decision.reason if decision else "",
    )


def csv_cell(value):
    # Excel also evaluates formulas in CSV text cells; export staff-written reasons as literals.
    if isinstance(value, str) and (
        value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))
    ):
        return "'" + value
    return value


@permission_needed("core.export_data")
@require_GET
@never_cache
@transaction.atomic
def export(request):
    kind = request.GET.get("format", "csv")
    if kind not in ExportLog.Format.values:
        return HttpResponseBadRequest("Choose CSV or XLSX.")
    if not request.GET.get("term"):
        return HttpResponseBadRequest("Choose a term before exporting.")
    term = selected_term(request.GET["term"])
    # Only lock request rows: the nullable section joins cannot be locked in PostgreSQL.
    rows = (
        Request.objects.filter(term=term)
        .select_for_update(of=("self",))
        .select_related(
            "term",
            "student",
            "course",
            "requested_section",
            "granted_section",
        )
        .prefetch_related(
            Prefetch(
                "decisions",
                queryset=Decision.objects.select_related("actor").order_by("-created_at", "-pk"),
                to_attr="export_decisions",
            )
        )
        .order_by("pk")
    )
    values = [export_row(row) for row in rows]
    if kind == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        writer = csv.writer(response)
        writer.writerow(EXPORT_COLUMNS)
        writer.writerows([[csv_cell(value) for value in row] for row in values])
    else:
        book = Workbook()
        sheet = book.active
        sheet.title = "Requests"
        sheet.append(EXPORT_COLUMNS)
        for row in values:
            sheet.append(row)
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # preserve literal text, including leading '='
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        stream = io.BytesIO()
        book.save(stream)
        book.close()
        response = HttpResponse(
            stream.getvalue(),
            content_type=("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        )
    ExportLog.objects.create(actor=request.user, term=term, file_format=kind, row_count=len(values))
    response["Content-Disposition"] = f'attachment; filename="capsis-{term.code}-requests.{kind}"'
    return response

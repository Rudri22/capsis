"""Read-only semester history views with evidence and final-registration observations."""

from collections import Counter
from types import SimpleNamespace

from django.core.paginator import Paginator
from django.db.models import Count, Max, Min, Q
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from accounts.decorators import permission_needed
from core.models import Course, Section

from .history_models import OUTCOMES, HistoricalBatch, HistoricalRequest


def current_batch(term):
    return HistoricalBatch.objects.filter(term=term, active=True).first()


def registration_label(row, enrollments):
    if row.placed_crn and (row.student, row.placed_crn) in enrollments:
        return "Present in final schedule"
    if row.placed_crn and row.decision_data.get("in_schedule_file"):
        return "Recorded placement not found in final schedule"
    if row.decision_data.get("in_schedule_file"):
        return "Final schedule available; no recorded placement to compare"
    return "Final schedule coverage not recorded"


def render_archive(request, term, kind):
    batch = current_batch(term)
    if not batch:
        return None
    rows = batch.requests.exclude(outcome="duplicate")
    context = {
        "term": term,
        "batch": batch,
        "active_page": kind,
        "kind": kind,
        "outcome_choices": [(key, label) for key, label in OUTCOMES.items() if key != "duplicate"],
        "duplicate_count": batch.requests.filter(outcome="duplicate").count(),
    }
    if kind == "dashboard":
        context.update(
            count=rows.count(),
            students=rows.values("student").distinct().count(),
            coverage=rows.aggregate(first=Min("submitted_at"), last=Max("submitted_at")),
            undated=rows.filter(submitted_at=None).count(),
            evidence_counts=Counter(rows.values_list("evidence_source", flat=True)),
            outcome_counts=[
                {"label": OUTCOMES[value], "count": count}
                for value, count in Counter(rows.values_list("outcome", flat=True)).items()
            ],
        )
        return render(request, "workflow/history_dashboard.html", context)
    query = request.GET.get("q", "").strip()[:80]
    selected_course = request.GET.get("course", "").strip()[:20]
    if kind == "requests":
        rows = rows.filter(error_type="capacity")
        if not selected_course:
            if query:
                rows = rows.filter(course__icontains=query)
            counts = list(rows.values("course").annotate(count=Count("pk")).order_by("course"))
            codes = {row["course"] for row in counts}
            catalogue = {c.code: c for c in Course.objects.filter(code__in=codes)}
            courses = []
            for row in counts:
                course = catalogue.get(
                    row["course"], SimpleNamespace(code=row["course"], title="", level=999)
                )
                course.request_count = row["count"]
                course.section_count = term.sections.filter(course__code=course.code).count()
                courses.append(course)
            courses.sort(key=lambda c: (c.level, c.code))
            context.update(courses=courses, query=query, request_type="capacity", outcome="")
            return render(request, "workflow/course_list.html", context)
    if selected_course:
        rows = rows.filter(course=selected_course)
    if query:
        rows = rows.filter(
            Q(student__icontains=query) | Q(course__icontains=query) | Q(source_id__icontains=query)
        )
    outcome = request.GET.get("outcome", "")
    if outcome in OUTCOMES:
        rows = rows.filter(outcome=outcome)
    source = request.GET.get("source", "")
    if source in ("staff_note", "override", "schedule"):
        rows = rows.filter(evidence_source=source)
    page = Paginator(rows, 40).get_page(request.GET.get("page"))
    observed = set(
        batch.enrollments.filter(student__in=[r.student for r in page]).values_list(
            "student", "crn"
        )
    )
    for row in page:
        row.registration_label = registration_label(row, observed)
    filters = request.GET.copy()
    filters.pop("page", None)
    filters["term"] = term.pk
    context.update(
        page=page,
        query=query,
        outcome=outcome,
        source=source,
        selected_course_code=selected_course,
        filter_query=filters.urlencode(),
    )
    if kind == "requests" and selected_course:
        from .course_capacity import capacity_context

        context.update(capacity_context(request, term))
    return render(request, "workflow/history_records.html", context)


@permission_needed("core.view_request")
@require_GET
@never_cache
def request_detail(request, pk):
    from . import services
    from .views import term_for

    term = term_for(request)
    row = get_object_or_404(HistoricalRequest, pk=pk, batch__term=term, batch__active=True)
    batch = row.batch
    enrollments = list(batch.enrollments.filter(student=row.student).order_by("course", "crn"))
    seen = {(e.student, e.crn) for e in enrollments}
    for enrollment in enrollments:
        for meeting in enrollment.meetings:

            def clock(value):
                try:
                    minute = int(float(value))
                    return f"{minute // 60:02}:{minute % 60:02}"
                except (ValueError, TypeError):
                    return "TBA"

            meeting["time_label"] = (
                f"{meeting['days']} "
                f"{clock(meeting['start_minute'])}–{clock(meeting['end_minute'])}"
            )
    row.registration_label = registration_label(row, seen)
    course = Course.objects.filter(code=row.course).first()
    codes = [row.course]
    if course:
        codes = list(
            Course.objects.filter(pk__in=services.budget_family(term, course.pk)).values_list(
                "code", flat=True
            )
        )
    overrides = (
        batch.overrides.filter(student=row.student)
        .filter(
            Q(course__in=codes) | Q(crn__in=[c for c in (row.requested_crn, row.placed_crn) if c])
        )
        .order_by("source_row")
    )
    context = {
        "term": term,
        "row": row,
        "batch": batch,
        "enrollments": enrollments,
        "overrides": overrides,
        "other_requests": batch.requests.filter(student=row.student).exclude(outcome="duplicate"),
        "placed_section": Section.objects.filter(term=term, crn=row.placed_crn).first(),
        "active_page": "solutions",
    }
    template = (
        "workflow/history_request_panel.html"
        if request.GET.get("drawer") == "1"
        else "workflow/history_request.html"
    )
    return render(request, template, context)

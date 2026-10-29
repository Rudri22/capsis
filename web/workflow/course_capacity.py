"""Course-first capacity workspace, scoped to the selected semester."""

from collections import Counter
from urllib.parse import urlencode

from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from core.models import Course

from . import services
from .section_data import section_issues


def course_list(request, term):
    request_type = "all" if request.GET.get("request_type") == "all" else "capacity"
    rows = term.requests.select_related("course")
    if request_type == "capacity":
        rows = rows.filter(error_type="capacity")
    query = request.GET.get("q", "").strip()[:80]
    if query:
        rows = rows.filter(Q(course__code__icontains=query) | Q(course__title__icontains=query))
    plan = services.latest_plan(term)
    if request.GET.get("outcome") and plan:
        rows = rows.filter(plan_items__plan=plan, plan_items__outcome=request.GET["outcome"])
    counts = Counter(rows.values_list("course_id", flat=True))
    courses = list(Course.objects.filter(pk__in=counts).order_by("level", "code"))
    for course in courses:
        course.request_count = counts[course.pk]
        course.section_count = term.sections.filter(course=course).count()
    return render(
        request,
        "workflow/course_list.html",
        {
            "term": term,
            "courses": courses,
            "request_type": request_type,
            "query": query,
            "outcome": request.GET.get("outcome", ""),
            "active_page": "requests",
        },
    )


def capacity_context(request, term):
    course = get_object_or_404(
        Course.objects.filter(requests__term=term).distinct(), code=request.GET.get("course")
    )
    balances = services.seat_balances(term)
    sections = list(
        term.sections.filter(course=course)
        .select_related("workflow_restriction")
        .prefetch_related("meetings", "enrolled_students")
    )
    available, extra_left, extra_total, expandable, unchecked = 0, 0, 0, 0, 0
    for section in sections:
        section.balance = balances[section.pk]
        section.issues = section_issues(section)
        rule = getattr(section, "workflow_restriction", None)
        section.closed = bool(rule and rule.no_additional_students)
        section.rooms = sorted(
            {m.room for m in section.meetings.all() if m.room}
            | ({section.room} if section.room else set())
        )
        section.expandable = (
            max(0, section.room_capacity - section.balance["limit"])
            if section.balance["limit"] is not None and not section.closed
            else 0
        )
        if section.issues:
            unchecked += 1
            continue
        available += section.balance["available"] or 0
        if not section.closed:
            extra_left += section.balance["extra_remaining"] or 0
            extra_total += section.balance["extra"]
            expandable += section.expandable
    request_type = request.GET.get("request_type", "capacity")
    return {
        "selected_course": course,
        "course_sections": sections,
        "seats_available": available,
        "extra_left": extra_left,
        "extra_total": extra_total,
        "room_to_expand": expandable,
        "unchecked_sections": unchecked,
        "request_type": request_type,
        "seat_action_query": urlencode(
            {
                "term": term.pk,
                "return_to": "course",
                "course": course.code,
                "request_type": request_type,
            }
        ),
        "course_list_url": reverse("workflow:requests")
        + f"?term={term.pk}&request_type={request_type}",
    }

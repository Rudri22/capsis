"""Course-first capacity workspace, scoped to the selected semester."""

from collections import Counter
from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.decorators import permission_needed
from core.models import Course

from . import services
from .models import CourseSeatBudget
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
        course.section_count = term.sections.filter(
            course_id__in=services.budget_family(term, course.pk)
        ).count()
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
    course = get_object_or_404(Course.objects.all(), code=request.GET.get("course"))
    from .history_models import HistoricalRequest

    family = services.budget_family(term, course.pk)
    if (
        not term.requests.filter(course_id__in=family).exists()
        and not HistoricalRequest.objects.filter(
            batch__term=term,
            batch__active=True,
            course__in=Course.objects.filter(pk__in=family).values("code"),
        ).exists()
    ):
        raise Http404
    balances = services.seat_balances(term)
    sections = list(
        term.sections.filter(course_id__in=services.budget_family(term, course.pk))
        .select_related("workflow_restriction", "headroom")
        .prefetch_related("meetings", "enrolled_students")
    )
    reserve_remaining, reserve_total, reserve_used, unchecked = 0, 0, 0, 0
    shared_remaining = {}
    for section in sections:
        section.balance = balances[section.pk]
        section.issues = section_issues(section)
        if section.balance["reserve_remaining"] is None:
            section.issues.append("Verified headroom data is missing.")
        rule = getattr(section, "workflow_restriction", None)
        section.closed = bool(rule and rule.no_additional_students)
        source = services.snapshot(section)
        section.rooms = (
            [source.room]
            if source and source.room
            else sorted(
                {m.room for m in section.meetings.all() if m.room}
                | ({section.room} if section.room else set())
            )
        )
        if source and source.resources is not None:
            section.rooms = sorted({m.room for m in section.meetings.all() if m.room})
        if section.issues:
            unchecked += 1
            continue
        if not section.closed:
            pool = services.shared_pool(section)
            if pool:
                shared_remaining[pool] = section.balance["reserve_remaining"] or 0
            else:
                reserve_remaining += section.balance["reserve_remaining"] or 0
            reserve_total += section.balance["reserve_total"] or 0
            reserve_used += section.balance["reserve_used"] or 0
    reserve_remaining += sum(shared_remaining.values())
    request_type = request.GET.get("request_type", "capacity")
    used = 0
    plan = services.latest_plan(term)
    if plan:
        used = sum(balances[s.pk]["approved"] for s in sections)
    budget = CourseSeatBudget.objects.filter(term=term, course=course).first()
    if budget:
        budget.seats = services.course_budget(term, course.pk)
    budget_left = max(0, budget.seats - used) if budget else 0
    return {
        "selected_course": course,
        "has_headroom_source": services.SeatHeadroom.objects.filter(section__term=term).exists(),
        "seat_budget": budget,
        "budget_used": used,
        "budget_left": budget_left,
        "assignable": services.assignable_capacity(
            term, [s for s in sections if not s.issues and not s.closed], balances, budget_left
        ),
        "budget_family_codes": list(
            Course.objects.filter(pk__in=services.budget_family(term, course.pk)).values_list(
                "code", flat=True
            )
        ),
        "course_sections": sections,
        "reserve_remaining": reserve_remaining,
        "reserve_total": reserve_total,
        "reserve_used": reserve_used,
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


@permission_needed("core.upload_data")
@require_POST
@transaction.atomic
def save_budget(request):
    from core.models import Term

    from .views import term_for

    term = term_for(request)
    if not term:
        raise Http404
    Term.objects.select_for_update().get(pk=term.pk)
    course = get_object_or_404(Course, pk=request.POST.get("course"))
    if not term.sections.filter(course_id__in=services.budget_family(term, course.pk)).exists():
        raise Http404
    value = request.POST.get("seats", "")
    target = (
        reverse("workflow:requests") + "?" + urlencode({"term": term.pk, "course": course.code})
    )
    used = 0
    plan = services.latest_plan(term)
    if plan:
        balances = services.seat_balances(term)
        used = sum(
            balances[s.pk]["approved"]
            for s in term.sections.filter(course_id__in=services.budget_family(term, course.pk))
        )
    if not value.isdecimal() or int(value) > 32767 or int(value) < used:
        messages.error(request, f"Enter a budget from {used} to 32767 seats.")
        return redirect(target)
    budget, _ = CourseSeatBudget.objects.get_or_create(
        term=term, course=course, defaults={"seats": 0}
    )
    before = budget.seats
    CourseSeatBudget.objects.filter(
        term=term, course_id__in=services.budget_family(term, course.pk)
    ).update(seats=int(value), from_history=False)
    budget.seats = int(value)
    services.record(
        request.user,
        term,
        "course_seat_budget",
        course=course.pk,
        before=before,
        seats=budget.seats,
    )
    messages.success(request, "Course budget saved. Regenerate any existing solution.")
    return redirect(target)

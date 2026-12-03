"""Course-first capacity workspace, scoped to the selected semester."""

from collections import Counter, defaultdict
from urllib.parse import urlencode

from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from core.models import Course

from . import demo_tree, services
from .section_data import section_issues


def review_capacity_rows(term, course, balances):
    """Read-only course capacity for the pinned student-review reference."""
    sections = list(
        term.sections.filter(course_id__in=services.course_family(term, course.pk))
        .select_related("course", "headroom").prefetch_related("meetings")
    )
    sections.sort(key=lambda s: (s.course.code, not s.number.isdecimal(),
                                 int(s.number) if s.number.isdecimal() else s.number))
    for section in sections:
        section.display_seats = balances[section.pk]
        start = section.display_seats["starting_available"]
        available = section.display_seats["available"]
        section.extra_seats_used = start - available if None not in (start, available) else 0
        check = section.display_seats.get("seat_check", {})
        section.reference_capacity = check.get("capacity", section.display_seats["room_capacity"])
        section.reference_shared = check.get("shared_with", [])
        section.reference_shared_enrolled = check.get("enrolled")
        section.reference_shared_agreed = check.get("agreed", 0)
        section.reference_limiting_room = (
            check.get("room")
            if section.reference_capacity != section.display_seats["room_capacity"] else ""
        )
        source = services.snapshot(section)
        section.capacity_rooms = sorted({m.room for m in section.meetings.all() if m.room})
        if not section.capacity_rooms:
            section.capacity_rooms = [source.room if source and source.room else section.room]
    return sections


def review_progress(requests, recommendations, reviews):
    totals = defaultdict(lambda: {"total": 0, "reviewed": 0})
    if recommendations:
        for course_id, request_id in requests.filter(pk__in=recommendations).values_list(
            "course_id", "pk"
        ):
            totals[course_id]["total"] += 1
            totals[course_id]["reviewed"] += request_id in reviews
    return totals


def course_list(request, term, review):
    from .review_export import completed_rows

    request_type = "all" if request.GET.get("request_type") == "all" else "capacity"
    rows = term.requests.select_related("course")
    if request_type == "capacity":
        rows = rows.filter(error_type="capacity")
    demo_available = demo_tree.available(term)
    generated = demo_available and demo_tree.has_generated(term)
    recommendations = demo_tree.results(term) if generated else {}
    reviews = demo_tree.department_reviews(term) if recommendations else {}
    progress = review_progress(rows, recommendations, reviews)
    courses_left = sum(item["reviewed"] < item["total"] for item in progress.values())
    query = request.GET.get("q", "").strip()[:80]
    _, all_reviews_complete = completed_rows(term, request_type=request_type)
    if query:
        rows = rows.filter(Q(course__code__icontains=query) | Q(course__title__icontains=query))
    plan = services.latest_plan(term)
    if request.GET.get("outcome") and plan:
        rows = rows.filter(plan_items__plan=plan, plan_items__outcome=request.GET["outcome"])
    counts = Counter(rows.values_list("course_id", flat=True))
    courses = list(Course.objects.filter(pk__in=counts).order_by("level", "code"))
    for course in courses:
        course.request_count = counts[course.pk]
        course.review_progress = progress.get(course.pk)
        course.review_complete = bool(
            course.review_progress
            and course.review_progress["reviewed"] == course.review_progress["total"]
        )
        course.section_count = term.sections.filter(
            course_id__in=services.course_family(term, course.pk)
        ).count()
    return render(
        request,
        "workflow/course_list.html",
        {
            **review,
            "term": term,
            "courses": courses,
            "demo_tree_available": demo_available,
            "demo_generated": generated,
            "demo_counts": Counter(recommendations.values()),
            "courses_left": courses_left,
            "all_reviews_complete": all_reviews_complete,
            "courses_total": len(progress),
            "courses_completed": len(progress) - courses_left,
            "request_type": request_type,
            "query": query,
            "outcome": request.GET.get("outcome", ""),
            "active_page": "requests",
        },
    )


def capacity_context(request, term):
    course = get_object_or_404(Course.objects.all(), code=request.GET.get("course"))
    from .history_models import HistoricalRequest

    family = services.course_family(term, course.pk)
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
    plan = services.latest_plan(term)
    replay = not plan and demo_tree.available(term)
    replay_balances = {}
    if replay:
        replay_balances, _ = demo_tree.section_balances(
            term, demo_tree.results(term), demo_tree.review_records(term)
        )
    sections = list(
        term.sections.filter(course_id__in=services.course_family(term, course.pk))
        .select_related("workflow_restriction", "headroom")
        .prefetch_related("meetings", "enrolled_students")
    )
    reserve_remaining, reserve_total, reserve_used, unchecked = 0, 0, 0, 0
    shared_remaining = {}
    for section in sections:
        section.balance = balances[section.pk]
        section.replay_balance = replay_balances.get(section.pk)
        section.display_seats = section.replay_balance if replay else section.balance
        starting = section.display_seats["starting_available"]
        available = section.display_seats["available"]
        section.extra_seats_used = (
            starting - available if starting is not None and available is not None else 0
        )
        section.issues = (
            [] if replay and section.replay_balance["available"] is not None
            else section_issues(section)
        )
        if (
            section.replay_balance["available"] if replay else section.balance["reserve_remaining"]
        ) is None:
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
    return {
        "selected_course": course,
        "setup_locked": services.setup_locked(term),
        "has_headroom_source": services.SeatHeadroom.objects.filter(section__term=term).exists(),
        "replay_seat_baseline": replay,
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

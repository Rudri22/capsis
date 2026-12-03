import csv
import io
from collections import Counter
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, Exists, OuterRef, Q, When
from django.http import FileResponse, Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from openpyxl import Workbook

from accounts.decorators import permission_needed
from core.models import Request, Student, Term
from core.reporting import csv_cell, selected_term
from core.reporting_models import ExportLog

from . import communications, demo_tree, enrollment, services
from .forms import EnrollmentForm, RevisionForm, SemesterForm
from .models import (
    Audit,
    EnrollmentBatch,
    Item,
    Offer,
    ReviewFacts,
    Semester,
    StudentAccess,
    Verification,
)
from .tasks import deliver_offers


def term_for(request):
    value = request.GET.get("term") or request.session.get("selected_term")
    if not value:
        return None
    term = selected_term(str(value))
    request.session["selected_term"] = term.pk
    return term


def url(name, term, **values):
    return reverse("workflow:" + name) + "?" + urlencode({"term": term.pk, **values})


def item_state(item):
    verification = Verification.objects.filter(item=item).first()
    offer = item.offers.filter(active=True, revision=item.revision).first()
    if verification and verification.status != "unverified":
        return verification.status
    if offer and offer.reply == "declined":
        return "declined"
    if item.approval == "approved" and (not offer or offer.delivery != "sent"):
        return "needs_attention"
    if offer and offer.expires_at <= timezone.now() and offer.reply == "waiting":
        return "expired"
    if offer and offer.reply == "waiting" and item.outcome in ("conditional", "alternative"):
        return "awaiting_response"
    if item.approval == "approved":
        return "awaiting_registration" if item.section_id else "cannot_accommodate"
    return "unverified"


def labeled(value):
    return value.replace("_", " ").capitalize()


def rows_for(request, term, plan, demo_results=None):
    demo_results = demo_results or {}
    rows = list(
        term.requests.select_related("student", "course", "requested_section", "submission")
        .filter(**({"course__code": request.GET["course"]} if request.GET.get("course") else {}))
        .order_by("submitted_at", "pk")
    )
    items = {i.request_id: i for i in plan.items.select_related("section__course")} if plan else {}
    facts = {f.request_id: f for f in ReviewFacts.objects.filter(request__term=term)}
    section_catalog = {section.pk: section for section in term.sections.all()}
    for row in rows:
        row.requested_sections = sorted(
            (section_catalog[pk] for pk in services.preferred_section_ids(row)
             if pk in section_catalog and section_catalog[pk].course_id == row.course_id),
            key=lambda section: (
                not section.number.isdigit(),
                int(section.number) if section.number.isdigit() else section.number,
            ),
        )
        row.item = items.get(row.pk)
        row.priority_label = facts[row.pk].priority if row.pk in facts else "Not assessed"
        if not row.item:
            row.demo_choice = demo_results.get(str(row.pk))
            row.outcome_label = demo_tree.LABELS.get(row.demo_choice, "Awaiting recommendation")
        elif row.item.approval == Item.Approval.PENDING and not row.item.section_id:
            row.outcome_label = "Human Intervention Needed"
        else:
            row.outcome_label = row.item.get_outcome_display()
        row.approval_label = row.item.get_approval_display() if row.item else "Not reviewed"
        row.offer = (
            row.item.offers.filter(active=True, revision=row.item.revision).first()
            if row.item
            else None
        )
        row.registration = item_state(row.item) if row.item else "unverified"
        row.registration_label = labeled(row.registration)
        row.response_label = (
            "Not offered"
            if not row.offer
            else "Not issued"
            if row.offer.delivery != "sent"
            else "Expired"
            if row.offer.reply == "waiting" and row.offer.expires_at <= timezone.now()
            else "Not required"
            if row.offer.reply == "waiting" and row.item.outcome in ("accepted", "cannot")
            else row.offer.get_reply_display()
        )
    if request.GET.get("request_type") == "capacity":
        rows = [row for row in rows if row.error_type == "capacity"]
    query = request.GET.get("q", "").strip()[:80]
    if query:
        rows = [
            r
            for r in rows
            if query.lower() in r.student.pseudonym.lower()
            or query.lower() in r.course.code.lower()
            or query == str(r.pk)
        ]
    for name, getter in {
        "outcome": lambda r: r.item.outcome if r.item else "",
        "approval": lambda r: r.item.approval if r.item else "",
        "course": lambda r: r.course.code,
        "registration": lambda r: r.registration,
        "email": lambda r: r.offer.delivery if r.offer else "pending",
    }.items():
        value = request.GET.get(name, "")
        if value:
            rows = [r for r in rows if getter(r) == value]

    section_id = request.GET.get("section")
    if section_id:
        rows = [
            row for row in rows if section_id in map(str, services.preferred_section_ids(row))
        ]

    def submitted(row, direction):
        return (
            row.submitted_at is None,
            direction * row.submitted_at.timestamp() if row.submitted_at else 0,
        )

    ordering = {
        "submitted": lambda r: submitted(r, 1),
        "newest": lambda r: submitted(r, -1),
        "student": lambda r: r.student.pseudonym,
        "course": lambda r: r.course.code,
        "priority": lambda r: -(facts[r.pk].priority if r.pk in facts else -1),
        "year_asc": lambda r: (not r.student.class_level, r.student.class_level),
        "year_desc": lambda r: (not r.student.class_level, -r.student.class_level),
    }
    primary = request.GET.get("sort")
    if primary not in ordering:
        primary = "submitted"
    secondary = request.GET.get("then_by")
    if secondary not in ordering or secondary == primary:
        secondary = "submitted"
    # The stable primary sort keeps the secondary order within each group.
    rows.sort(key=ordering[secondary])
    if primary != secondary:
        rows.sort(key=ordering[primary])
    return rows


@permission_needed("core.view_request")
@require_GET
@never_cache
def dashboard(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    from .history import render_archive

    archived = render_archive(request, term, "dashboard")
    if archived is not None:
        return archived
    if hasattr(term, "setup") and not term.setup.onboarding_complete:
        if request.user.has_perm("core.upload_data"):
            return redirect("workflow:semester_onboarding", pk=term.pk)
        return render(request, "workflow/semester_pending.html", {"term": term, "onboarding": True})
    setup, _ = Semester.objects.get_or_create(term=term)
    from .intake_lifecycle import collection_state, generation_blocker

    collection = collection_state(term)
    from .department_schedules import reconstructed_schedules, unmatched_requests

    if request.GET.get("status") == "1":
        return JsonResponse({"token": collection["token"]})
    plan = services.latest_plan(term)
    reconstructed = reconstructed_schedules(term) if collection["stage"] == "schedules" else {}
    walkthrough_ready = bool(reconstructed) and not unmatched_requests(term).exclude(
        student__pseudonym__in=reconstructed
    ).exists()
    count = term.requests.count()
    unique = term.requests.values("student_id").distinct().count()
    phase = "Forms open" if setup.forms_open else "Ready for analysis"
    cards = []
    review = None
    if plan:
        totals = plan.items.aggregate(
            total=Count("pk"),
            reviewed=Count("pk", filter=~Q(approval=Item.Approval.PENDING)),
        )
        pending = totals["reviewed"] < totals["total"]
        if totals["total"]:
            review = {**totals, "unit": "requests"}
        phase = "Coordinator review" if pending else "Registration tracking"
        if pending:
            counts = Counter(plan.items.values_list("outcome", flat=True))
            cards = [
                {
                    "label": label,
                    "value": counts[value],
                    "url": url("requests", term, outcome=value),
                }
                for value, label in Item.Outcome.choices
            ]
    elif walkthrough_ready:
        from .course_capacity import review_progress

        recommendations = demo_tree.results(term)
        if recommendations:
            progress = review_progress(
                term.requests.filter(error_type="capacity"),
                recommendations,
                demo_tree.department_reviews(term),
            )
            if progress:
                review = {
                    "total": len(progress),
                    "reviewed": sum(row["reviewed"] == row["total"] for row in progress.values()),
                    "unit": "courses",
                }
    section_count = term.sections.count()
    from .section_data import section_issues

    section_problems = [
        s.pk
        for s in term.sections.select_related("workflow_restriction").prefetch_related(
            "meetings", "enrolled_students"
        )
        if section_issues(s)
    ]
    readiness_checks = [
        {
            "ready": count > 0,
            "label": "Requests loaded" if count else "Requests missing",
            "detail": f"{count} requests" if count else "Load this semester's requests.",
            "action": "" if count else reverse("core:upload") + f"?term={term.pk}",
            "action_label": "Import requests",
        },
        {
            "ready": section_count > 0,
            "label": "Sections loaded" if section_count else "Sections missing",
            "detail": f"{section_count} sections"
            if section_count
            else "Load this semester's sections.",
            "action": "" if section_count else reverse("core:upload") + f"?term={term.pk}",
            "action_label": "Import sections",
        },
        {
            "ready": not section_problems and section_count > 0,
            "label": "Section limits and meeting times checked"
            if not section_problems and section_count
            else "Section data needs attention",
            "detail": f"{len(section_problems)} section{'s' if len(section_problems) != 1 else ''} "
            f"need{'s' if len(section_problems) == 1 else ''} fixing."
            if section_problems
            else "Capacities and meeting times are present and consistent."
            if section_count
            else "Load section data to check capacities and times.",
            "action": url("section_data", term),
            "action_label": "Fix section data" if section_problems else "Check section data",
        },
    ]
    if hasattr(term, "setup"):
        from .setup_data import setup_checks

        setup_url = reverse("workflow:semester_setup", args=[term.pk])
        checks = setup_checks(term)
        for check in readiness_checks:
            if check["action"] == url("section_data", term):
                check["action"] = setup_url + "?step=rooms"
                check["action_label"] = "Review rooms and meetings"
            else:
                check["action"] = setup_url + "?step=review"
                check["action_label"] = "Review semester settings"
        readiness_checks.extend(
            {
                "ready": ready,
                "label": title,
                "detail": detail,
                "action": setup_url,
                "action_label": "Semester setup",
            }
            for ready, title, detail in checks[2:]
        )
        if term.setup.intake_provider in ("google", "google_app"):
            from .google_forms import readiness

            if term.setup.intake_provider == "google_app":
                from .google_intake import readiness

            ready, detail = readiness(term)
            readiness_checks.append(
                {
                    "ready": ready,
                    "label": "Google response copies",
                    "detail": detail,
                    "action": reverse(
                        "workflow:google_intake"
                        if term.setup.intake_provider == "google_app"
                        else "workflow:google_form",
                        args=[term.pk],
                    ),
                    "action_label": "Google form controls",
                }
            )
    data_ready = all(check["ready"] for check in readiness_checks)
    if not setup.forms_open and not plan and not data_ready:
        phase = "Data incomplete"
    return render(
        request,
        "workflow/dashboard.html",
        {
            "term": term,
            "setup": setup,
            "collection": collection,
            "plan": plan,
            "phase": phase,
            "count": count,
            "students": unique,
            "cards": cards,
            "last_import": term.enrollment_batches.filter(confirmed_at__isnull=False).first(),
            "section_count": section_count,
            "readiness_checks": readiness_checks,
            "can_generate": (
                data_ready
                and not setup.forms_open
                and not generation_blocker(term, setup, collection["stage"])
            ),
            "readiness_attention": [check for check in readiness_checks if not check["ready"]],
            "readiness_ready": sum(check["ready"] for check in readiness_checks),
            "replay_review_available": services.replay_review_available(term),
            "walkthrough_ready": walkthrough_ready,
            "review": review,
            "setup_locked": services.setup_locked(term),
            "active_page": "dashboard",
        },
    )


@permission_needed("core.view_request")
@require_GET
@never_cache
def requests_page(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    from .history import render_archive

    archived = render_archive(request, term, "requests")
    if archived is not None:
        return archived
    from .course_capacity import capacity_context, course_list, review_progress

    if not request.GET.get("course"):
        plan = services.latest_plan(term)
        review = plan_review_context(term, plan) if plan else {}
        return course_list(request, term, review)
    params = request.GET.copy()
    params["request_type"] = "all" if params.get("request_type") == "all" else "capacity"
    request.GET = params
    plan = services.latest_plan(term)
    demo_results = demo_tree.results(term) if not plan else {}
    demo_reviews = demo_tree.department_reviews(term) if not plan else {}
    course_context = capacity_context(request, term)
    course_id = course_context["selected_course"].pk
    course_requests = term.requests.filter(course_id=course_id)
    if params["request_type"] == "capacity":
        course_requests = course_requests.filter(error_type="capacity")
    course_progress = review_progress(course_requests, demo_results, demo_reviews).get(course_id)
    from .review_export import completed_rows

    _, course_review_complete = completed_rows(
        term, course=course_context["selected_course"].code, request_type=params["request_type"])
    rows = rows_for(request, term, plan, demo_results)
    for row in rows:
        if getattr(row, "demo_choice", None):
            row.demo_department_decision = {True: "Agreed", False: "Disagreed"}.get(
                demo_reviews.get(row.pk), "Awaiting decision"
            )
    page = Paginator(rows, 20).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    params["term"] = term.pk
    all_params = params.copy()
    all_params.pop("outcome", None)
    tabs = [
        {
            "name": "All Requests",
            "value": "",
            "url": reverse("workflow:requests") + "?" + all_params.urlencode(),
        }
    ]
    for value, label in Item.Outcome.choices:
        tab_params = params.copy()
        tab_params["outcome"] = value
        tabs.append(
            {
                "name": label,
                "value": value,
                "url": reverse("workflow:requests") + "?" + tab_params.urlencode(),
            }
        )
    sort_labels = {
        "submitted": "Oldest requests first",
        "newest": "Newest requests first",
        "year_asc": "Year (E1 to E4)",
        "year_desc": "Year (E4 to E1)",
        "student": "Student reference (A–Z)",
    }
    if plan or "priority" in (params.get("sort"), params.get("then_by")):
        sort_labels["priority"] = "Highest review priority first"
    selected_sorts = [
        key for key in dict.fromkeys((params.get("sort"), params.get("then_by")))
        if key in sort_labels
    ]

    def sort_url(keys):
        updated = params.copy()
        for field in ("sort", "then_by", "drawer", "updated"):
            updated.pop(field, None)
        for field, key in zip(("sort", "then_by"), keys, strict=False):
            updated[field] = key
        updated["filters"] = "open"
        return "?" + updated.urlencode()

    active_sorts = [
        {
            "key": key,
            "label": sort_labels[key],
            "url": sort_url([value for value in selected_sorts if value != key]),
        }
        for key in selected_sorts
    ]
    available_sorts = [
        {"key": key, "label": label, "url": sort_url([*selected_sorts[:1], key])}
        for key, label in sort_labels.items()
        if key not in selected_sorts
    ]

    template = {
        "capacity-results": "workflow/requests_table.html",
        "course-capacity-panel": "workflow/course_capacity_panel.html",
    }.get(request.headers.get("HX-Target"), "workflow/requests.html")
    return render(
        request,
        template,
        {
            **course_context,
            "has_demo_results": bool(demo_results),
            "course_progress": course_progress,
            "course_review_complete": course_review_complete,
            "term": term,
            "plan": plan,
            "page": page,
            "tabs": tabs,
            "outcome": request.GET.get("outcome", ""),
            "filter_query": params.urlencode(),
            "query": request.GET,
            "requested_sections": [
                section for section in course_context["course_sections"]
                if section.course_id == course_id
            ],
            "active_sorts": active_sorts,
            "available_sorts": available_sorts,
            "courses": term.requests.order_by("course__code")
            .values_list("course__code", flat=True)
            .distinct(),
            "active_page": "requests",
        },
    )


def schedule_rows(sections, kinds=None):
    rows = []
    kinds = kinds or {}
    for section in sections:
        if getattr(section, "no_fixed_time", False):
            rows.append(
                {
                    "course": section.course.code,
                    "section": section.number,
                    "days": "—",
                    "time": "No fixed meeting time",
                    "kind": "unscheduled",
                    "change": kinds.get(section.pk, "Unchanged"),
                }
            )
        for meeting in services.meetings(section):
            rows.append(
                {
                    "course": section.course.code,
                    "section": section.number,
                    "crn": section.crn,
                    "days": meeting.days or "TBA",
                    "start": meeting.start_minute,
                    "end": meeting.end_minute,
                    "time": (
                        f"{meeting.start_minute // 60:02}:{meeting.start_minute % 60:02}–"
                        f"{meeting.end_minute // 60:02}:{meeting.end_minute % 60:02}"
                        if meeting.start_minute is not None and meeting.end_minute is not None
                        else "Unverified"
                    ),
                    "kind": getattr(meeting, "kind", "lecture"),
                    "change": kinds.get(section.pk, "Unchanged"),
                }
            )
    return sorted(rows, key=lambda row: (row["days"], row["time"], row["course"]))


def weekly_timetable(rows):
    sections = {}
    for row in rows:
        start, end, days = row.get("start"), row.get("end"), row["days"]
        if (
            start is None
            or end is None
            or not 0 <= start < end <= 1440
            or set(days) - set("MTWRFSU")
        ):
            continue
        section = sections.setdefault(
            row["crn"],
            {"course": row["course"], "section": row["section"], "crn": row["crn"], "meetings": []},
        )
        section["meetings"].append({"days": days, "start": start, "end": end})
    return list(sections.values())


def profile_data(student, term, plan):
    roster = term.student_roster.filter(access__student=student).first()
    if roster:
        from copy import copy

        student = copy(student)
        student.major = roster.major
        student.class_code = roster.class_code
        student.class_level = roster.class_level
    from .department_schedules import review_schedule

    current, linked_schedule, reconstructed, missing_schedule = review_schedule(student, term)
    proposed = {s.pk: s for s in current}
    kinds, current_kinds = {}, {}
    items = (
        list(
            plan.items.filter(request__student=student)
            .exclude(approval="rejected")
            .select_related("section__course", "drop_section")
        )
        if plan
        else []
    )
    for item in items:
        if item.drop_section_id:
            proposed.pop(item.drop_section_id, None)
            current_kinds[item.drop_section_id] = "Proposed to drop · conditional"
        if item.section_id:
            moved = [
                s
                for s in current
                if s.course_id == item.section.course_id and s.pk != item.section_id
            ]
            for section in moved:
                proposed.pop(section.pk, None)
                current_kinds[section.pk] = "Proposed move"
            proposed[item.section_id] = item.section
            kinds[item.section_id] = ("Moved" if moved else "Added") + (
                " · conditional" if item.drop_section_id else ""
            )
    conflicts = []
    proposed_list = list(proposed.values())
    for index, a in enumerate(proposed_list):
        for b in proposed_list[index + 1 :]:
            if services.overlaps(a, b):
                conflicts.append(f"{a.course.code} conflicts with {b.course.code}")
    return {
        "student": student,
        "current_sections": current,
        "current_schedule": schedule_rows(current, current_kinds),
        "linked_schedule": linked_schedule,
        "reconstructed_schedule": bool(reconstructed),
        "missing_schedule": missing_schedule,
        "proposed_schedule": schedule_rows(proposed_list, kinds),
        "conflicts": conflicts,
        "student_requests": term.requests.filter(student=student).select_related("course"),
        "has_plan": bool(plan),
    }


@permission_needed("core.view_request")
@require_GET
@never_cache
def request_detail(request, pk):
    row = get_object_or_404(
        Request.objects.select_related(
            "term", "student", "course", "requested_section__course", "submission"
        ),
        pk=pk,
    )
    term = term_for(request)
    if not term:
        return redirect("core:home")
    if row.term_id != term.pk:
        raise Http404
    plan = services.latest_plan(term)
    item = (
        plan.items.filter(request=row).select_related("section", "drop_section").first()
        if plan
        else None
    )
    if item and plan.input_digest != services.source_digest(term):
        item.validation_errors = list(item.validation_errors) + [
            "Section data or seat limits changed. Regenerate the plan before approval."
        ]
    facts = ReviewFacts.objects.filter(request=row).first()
    form = (
        RevisionForm(
            item=item,
            initial={
                "outcome": item.outcome,
                "section": item.section_id,
                "drop_section": item.drop_section_id,
                "priority": facts.priority if facts else 0,
                "eligibility_verified": facts.eligibility_verified if facts else False,
                "eligible": ("yes" if facts.eligible else "no")
                if facts and facts.eligible is not None
                else "",
                "graduation_checked": facts.graduation_checked if facts else False,
                "major_exception_approved": facts.major_exception_approved if facts else False,
                "reason": facts.evidence if facts else "",
            },
        )
        if item
        else None
    )
    filtered = rows_for(request, term, plan)
    ids = [r.pk for r in filtered]
    index = ids.index(row.pk) if row.pk in ids else -1
    params = request.GET.copy()
    params.pop("updated", None)
    params["term"] = term.pk

    def neighbor(offset):
        position = index + offset
        if index < 0 or position < 0 or position >= len(ids):
            return None
        return reverse("workflow:request", args=[ids[position]]) + "?" + params.urlencode()

    context = {
        "term": term,
        "row": row,
        "student_notes": getattr(getattr(row, "submission", None), "student_notes", []),
        "student_request_details": [
            answer for answer in getattr(getattr(row, "submission", None), "answers", [])
            if answer.get("id") == "petition_number" and answer.get("value")
        ],
        "item": item,
        "form": form,
        "seat_balance": services.seat_balances(term).get(item.section_id) if item else None,
        "previous": neighbor(-1),
        "next": neighbor(1),
        "active_page": "requests",
        "filter_query": params.urlencode(),
        **profile_data(row.student, term, plan),
    }
    requested_sections = sorted(
        term.sections.filter(pk__in=services.preferred_section_ids(row), course=row.course),
        key=lambda section: (
            not section.number.isdigit(),
            int(section.number) if section.number.isdigit() else section.number,
        ),
    )
    context["requested_sections"] = requested_sections
    context["section_previews"] = {
        section.pk: {
            **(weekly_timetable(schedule_rows([section])) or [{
                "course": row.course.code, "section": section.number, "crn": section.crn,
                "meetings": [],
            }])[0],
            "requestedChoice": True,
        }
        for section in requested_sections
    }
    context["initial_requested_section"] = requested_sections[0] if requested_sections else None
    context["current_week"] = weekly_timetable(context["current_schedule"])
    if requested_sections:
        requested = requested_sections[0]
        on_schedule = next(
            (section for section in context["current_week"] if section["crn"] == requested.crn),
            None,
        )
        if on_schedule is not None:
            on_schedule["requested"] = True
            on_schedule["registered"] = True
            context["requested_on_schedule"] = True
        else:
            preview = weekly_timetable(schedule_rows([requested], {}))
            if preview:
                preview[0]["requested"] = True
                context["current_week"].extend(preview)
            else:
                context["requested_time_missing"] = True
    context["proposed_week"] = weekly_timetable(context["proposed_schedule"])
    demo_run = demo_tree.saved_run(term)
    pending = demo_tree.pending_allocations(
        row, demo_run.get("recommendations", {}), demo_tree.review_records(term)
    )
    if plan:
        pending = [
            (other.section, {"crn": other.drop_section.crn} if other.drop_section else None)
            for other in plan.items.filter(request__student=row.student, approval="approved")
            .exclude(request=row).exclude(section=None)
            .select_related("section__course", "drop_section")
        ]
    context["pending_allocations"] = [section for section, _ in pending]
    pending_drops = {drop["crn"] for _, drop in pending if drop}
    context["review_current_sections"] = [
        section for section in context["current_sections"] if section.crn not in pending_drops
    ]
    for entry in context["current_week"]:
        if entry["crn"] in pending_drops:
            entry["previewLabel"] = "Pending drop"
    registered = {section.crn for section in context["current_sections"]}
    for section, _ in pending:
        if section.crn not in registered:
            for entry in weekly_timetable(schedule_rows([section])):
                entry["previewLabel"] = "Pending allocation"
                context["current_week"].append(entry)
    context["student_course_tabs"] = []
    for other in context["student_requests"].order_by("course__code"):
        tab_params = params.copy()
        for key in ("q", "section", "page"):
            tab_params.pop(key, None)
        tab_params["course"] = other.course.code
        context["student_course_tabs"].append({
            "course": other.course.code,
            "active": other.pk == row.pk,
            "pending": other.course_id in {section.course_id for section, _ in pending},
            "url": reverse("workflow:request", args=[other.pk]) + "?" + tab_params.urlencode(),
        })
    choice = demo_run.get("recommendations", {}).get(str(row.pk))
    if choice:
        context["demo_recommendation"] = demo_tree.LABELS[choice]
        context["demo_tree_recommendation"] = demo_tree.LABELS.get(
            demo_run.get("tree_predictions", {}).get(str(row.pk)), demo_tree.LABELS[choice]
        )
        context["demo_recommendation_detail"] = demo_tree.DETAILS[choice]
        context["demo_checks"] = demo_run.get("paths", {}).get(str(row.pk), [])
        context["demo_reason_bullets"] = demo_tree.reason_bullets(row, demo_run)
        allocation = demo_run.get("allocations", {}).get(str(row.pk))
        if allocation is not None:
            context["demo_allocator_review"] = allocation["review"]
            context["demo_suggested_section"] = term.sections.filter(
                pk=allocation["section_id"]
            ).first()
            context["show_allocator_section"] = bool(context["demo_suggested_section"]) and (
                context["demo_tree_recommendation"] != "Requested section"
                or len(requested_sections) != 1
                or allocation["section_id"] != requested_sections[0].pk
            )
    if request.user.has_perm("core.decide_request"):
        context["can_prepare_email"] = True
        if choice and not plan and request.GET.get("drawer") == "1":
            records = demo_tree.review_records(term)
            current = records.get(row.pk, {})
            recommendations = demo_run["recommendations"]
            assigned_id = demo_tree.assigned_sections(term, recommendations, records).get(row.pk)
            context["demo_review"] = {
                "agreed": current.get("agreed"),
                "reason": current.get("reason", ""),
                "recorded": bool(current),
                "already_registered": current.get("already_registered", False),
                "drop": current.get("drop") if assigned_id else None,
                "section": term.sections.filter(pk=assigned_id).first() if assigned_id else None,
            }
            review = context["demo_review"]
            if assigned_id:
                options = [(review["section"], review["drop"])] if review["section"] else []
            else:
                balances, _ = demo_tree.section_balances(term, recommendations, records)
                choices = (
                    {}
                    if context["missing_schedule"]
                    else demo_tree.section_options(
                        row, context["review_current_sections"], balances,
                        pending=context["pending_allocations"],
                    )
                )
                review["sections"] = [section for section, drop in choices.values() if not drop]
                review["conditional_sections"] = [
                    (section, drop) for section, drop in choices.values() if drop
                ]
                requested_ids = {section.pk for section in requested_sections}
                review["requested_options"] = [
                    (section, drop) for section, drop in choices.values()
                    if section.pk in requested_ids
                ]
                review["other_options"] = [
                    (section, drop) for section, drop in choices.values()
                    if section.pk not in requested_ids
                ]
                review["unavailable_requested"] = [
                    (section, "Student timetable needs linking" if context["missing_schedule"]
                     else demo_tree.section_option_issue(
                         row, section, context["review_current_sections"], balances,
                         pending=context["pending_allocations"],
                     ))
                    for section in requested_sections if section.pk not in choices
                ]
                options = [
                    (section, {"crn": drop.crn, "course": drop.course.code} if drop else None)
                    for section, drop in choices.values()
                ]
            context["section_previews"].update({
                section.pk: {**preview[0], "drop": drop}
                for section, drop in options
                if (preview := weekly_timetable(schedule_rows([section])))
            })
            for section in requested_sections:
                context["section_previews"][section.pk]["requestedChoice"] = True
        context["email_draft"] = communications.review_email_draft(row, item, demo_run)

    if choice:
        from . import decision_explanations

        context["demo_reason_bullets"] = decision_explanations.verified_factors(row, demo_run)
        records = demo_tree.review_records(term)
        context["model_placement_status"] = decision_explanations.placement_status(
            row, demo_run, context["current_sections"], context["missing_schedule"],
            review=records.get(row.pk),
        )
        context["model_guard_reasons"] = [
            check["evidence"] for check in demo_run.get("paths", {}).get(str(row.pk), [])
            if check.get("label") == "Historical class-standing guard"
        ]
        balances, _ = demo_tree.section_balances(term, demo_run["recommendations"], records)
        agreed_id = demo_tree.assigned_sections(
            term, demo_run["recommendations"], records
        ).get(row.pk)
        checks = {}
        for section in term.sections.filter(pk__in=context["section_previews"], course=row.course):
            checks[section.pk] = {
                **decision_explanations.section_check(
                    row, section, context["review_current_sections"],
                    context["pending_allocations"], context["missing_schedule"], balances,
                ),
                "requested": section.pk in services.preferred_section_ids(row),
                "agreed": section.pk == agreed_id,
                "confirmed": section.pk == agreed_id
                and records.get(row.pk, {}).get("already_registered", False),
                "suggested": section.pk == demo_run.get("allocations", {}).get(
                    str(row.pk), {}).get("section_id"),
            }
        context["section_explanation_checks"] = checks
        initial_id = getattr(context.get("demo_review", {}).get("section"), "pk", None)
        initial_id = initial_id or getattr(context["initial_requested_section"], "pk", None)
        context["initial_section_check"] = checks.get(initial_id)

    from .course_capacity import review_capacity_rows

    capacity_balances = balances if choice else services.seat_balances(term)
    context["review_capacity_sections"] = review_capacity_rows(term, row.course, capacity_balances)

    from .historical_test_replay import PREDICTIONS, evaluation

    replay = evaluation(term, request.user)
    if row.pk in replay.get("archive_requests", []):
        context["test_prediction"] = PREDICTIONS.get(replay["predictions"].get(str(row.pk)))
        context["has_test_replay"] = True
        schedule = replay["schedules"].get(str(row.student_id))
        context["has_test_schedule"] = schedule is not None
        context["test_schedule"] = [
            {
                **section,
                "display_meetings": [
                    (days, f"{start // 60:02}:{start % 60:02}", f"{end // 60:02}:{end % 60:02}")
                    for days, start, end in section["meetings"]
                ],
            }
            for section in schedule or []
        ]
    template = (
        "workflow/request_panel.html"
        if request.GET.get("drawer") == "1"
        else "workflow/request_detail.html"
    )
    response = render(request, template, context)
    if request.GET.get("updated"):
        response["HX-Trigger"] = "workflowChanged"
    return response


@permission_needed("core.view_request")
@require_GET
@never_cache
def student_profile(request, pk):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    student = get_object_or_404(Student.objects.filter(pk=pk, requests__term=term).distinct())
    return render(
        request,
        "workflow/profile.html",
        {
            "term": term,
            "active_page": "requests",
            **profile_data(student, term, services.latest_plan(term)),
        },
    )


@permission_needed("core.view_request")
@require_GET
@never_cache
def solutions(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    from .history import render_archive

    archived = render_archive(request, term, "solutions")
    if archived is not None:
        return archived
    explicit_preview = request.GET.get("preview") == "1"
    replay_available = request.user.has_perm(
        "core.generate_suggestions"
    ) and services.replay_review_available(term)
    if explicit_preview and not replay_available:
        raise Http404
    if replay_available and explicit_preview:
        from .department_schedules import (
            reconstructed_schedules,
            replay_identity_coverage,
            unmatched_requests,
        )

        reconstructed = reconstructed_schedules(term)
        missing = unmatched_requests(term)
        rows = (
            term.requests.select_related("course", "student")
            .annotate(has_schedule=~Exists(missing.filter(pk=OuterRef("pk"))))
            .order_by("-has_schedule", "course__code", "pk")
        )
        from .historical_test_replay import PREDICTIONS, evaluation

        evaluated = evaluation(term, request.user)
        if evaluated:
            rows = rows.annotate(
                test_scored=Case(When(pk__in=evaluated["predictions"], then=1), default=0),
                test_timetable=Case(When(student_id__in=evaluated["schedules"], then=1), default=0),
            ).order_by("-test_scored", "-test_timetable", "course__code", "pk")
        page = Paginator(rows, 25).get_page(request.GET.get("page"))
        archive_id_status, _ = replay_identity_coverage(term)
        archived_requests = set(evaluated.get("archive_requests", []))
        for row in page:
            if evaluated and row.pk in archived_requests:
                row.test_prediction = PREDICTIONS.get(
                    evaluated["predictions"].get(str(row.pk)), "Outside scored cohort"
                )
                row.has_test_schedule = str(row.student_id) in evaluated["schedules"]
            row.has_reconstructed_schedule = row.student.pseudonym in reconstructed
            row.review_status = (
                "Awaiting recommendation"
                if row.has_schedule or row.has_reconstructed_schedule
                else "Human Intervention Needed"
            )
            if row.has_reconstructed_schedule and not row.has_schedule:
                row.review_reason = "Reconstructed timetable linked for the demo."
            elif not row.has_schedule:
                status = archive_id_status.get(row.student.pseudonym)
                if status is True:
                    row.review_reason = "ID matched. A verified request-time schedule is needed."
                elif status is False:
                    row.review_reason = "ID recovered. Student is missing from this upload."
                else:
                    row.review_reason = "No verified schedule is linked to this request."
            else:
                row.review_reason = "Review the timetable and room limits."
        return render(
            request,
            "workflow/solutions.html",
            {
                "term": term,
                "active_page": "solutions",
                "replay_review": page,
                "test_replay": evaluated,
                "test_accuracy": 100 * evaluated["exact"] / evaluated["scored"]
                if evaluated and evaluated["scored"]
                else None,
                "missing_schedule_count": missing.exclude(
                    student__pseudonym__in=reconstructed
                ).count(),
                "reconstructed_student_count": len(reconstructed),
            },
        )
    return requests_page(request)


def plan_review_context(term, plan):
    items = (
        list(plan.items.select_related("request__student", "request__course", "section"))
        if plan
        else []
    )
    stale_plan = bool(plan and plan.input_digest != services.source_digest(term))
    if stale_plan:
        plan.warnings = [
            "Section data or seat limits changed. Regenerate the plan before approval."
        ]
        for item in items:
            item.validation_errors = list(item.validation_errors) + plan.warnings
    balances = services.seat_balances(term)
    for item in items:
        item.seat_balance = balances.get(item.section_id)
    intervention_items = [
        item
        for item in items
        if item.approval != Item.Approval.REJECTED
        and (
            item.validation_errors
            or (not item.section_id and item.approval == Item.Approval.PENDING)
        )
    ]
    from .intake_lifecycle import generation_blocker
    from .section_data import section_issues

    setup, _ = Semester.objects.get_or_create(term=term)
    can_generate = (
        not setup.forms_open
        and not generation_blocker(term, setup)
        and term.requests.exists()
        and term.sections.exists()
        and not any(
            section_issues(section)
            for section in term.sections.select_related("workflow_restriction").prefetch_related(
                "meetings", "enrolled_students"
            )
        )
    )
    if hasattr(term, "setup"):
        from .setup_data import setup_checks

        can_generate = can_generate and all(ready for ready, _, _ in setup_checks(term))
        if term.setup.intake_provider in ("google", "google_app"):
            from .google_forms import readiness

            if term.setup.intake_provider == "google_app":
                from .google_intake import readiness

            can_generate = can_generate and readiness(term)[0]
    return {
        "plan": plan,
        "intervention_items": intervention_items,
        "stale_plan": stale_plan,
        "can_generate": can_generate,
        "audits": Audit.objects.filter(term=term).select_related("actor")[:15],
    }


@permission_needed("core.generate_suggestions")
@require_POST
def action(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    kind = request.POST.get("action")
    if kind == "generate_demo_decisions":
        try:
            recommendations = demo_tree.generate(term, request.user)
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request,
                f"{demo_tree.MODEL_NAME} generated {len(recommendations)} recommendations."
            )
        return redirect(url("requests", term))
    try:
        if kind in ("close_forms", "reopen_forms"):
            if hasattr(term, "setup") and term.setup.intake_provider == "google_app":
                from .google_client import GoogleError
                from .google_intake import set_accepting

                connection = getattr(term, "google_intake", None)
                if not connection:
                    raise services.WorkflowError("Connect the Google-hosted student form first.")
                try:
                    set_accepting(connection, kind == "reopen_forms", request.user)
                except GoogleError as exc:
                    raise services.WorkflowError(str(exc)) from exc
                messages.success(request, "Student form collection updated.")
                return redirect(url("dashboard", term))
            if hasattr(term, "setup") and term.setup.intake_provider == "google":
                from .google_client import GoogleError
                from .google_forms import set_accepting

                connection = getattr(term, "google_form", None)
                if not connection:
                    raise services.WorkflowError("Connect the Google form first.")
                try:
                    set_accepting(connection, kind == "reopen_forms", request.user)
                except GoogleError as exc:
                    raise services.WorkflowError(str(exc)) from exc
                messages.success(request, "Google form collection updated.")
                return redirect(url("dashboard", term))
            with transaction.atomic():
                Term.objects.select_for_update().get(pk=term.pk)
                setup, _ = Semester.objects.get_or_create(term=term)
                if kind == "reopen_forms" and hasattr(term, "setup"):
                    from .setup_data import setup_checks

                    if term.plans.exists() or not all(ready for ready, _, _ in setup_checks(term)):
                        raise services.WorkflowError(
                            "Review Semester setup before reopening the student form."
                        )
                    if setup.closes_at and setup.closes_at <= timezone.now():
                        raise services.WorkflowError(
                            "Update the closing time in Semester setup first."
                        )
                    term.setup.published = True
                    term.setup.save(update_fields=["published"])
                setup.forms_open = kind == "reopen_forms"
                if not setup.forms_open and not hasattr(term, "setup"):
                    setup.closes_at = timezone.now()
                setup.save()
                if setup.forms_open:
                    term.plans.filter(active=True).update(active=False)
                    Offer.objects.filter(item__plan__term=term, active=True).update(active=False)
                services.record(request.user, term, kind)
        elif kind == "generate":
            services.generate(term, request.user)
        elif kind == "revalidate":
            plan = services.latest_plan(term)
            if not plan:
                raise services.WorkflowError("Generate a plan first.")
            with transaction.atomic():
                Term.objects.select_for_update().get(pk=term.pk)
                services.revalidate(plan)
                services.record(request.user, term, "revalidate")
        else:
            return HttpResponseBadRequest("Unknown action")
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
        if kind == "generate" and not services.latest_plan(term):
            return redirect(url("dashboard", term))
    else:
        if kind == "generate":
            messages.success(request, "Decisions are ready for review.")
        else:
            messages.success(request, "Semester workflow updated.")
    return redirect(url("requests" if kind in ("generate", "revalidate") else "dashboard", term))


@permission_needed("core.decide_request")
@require_POST
def demo_decision(request, pk):
    term = term_for(request)
    if not term:
        raise Http404
    row = get_object_or_404(term.requests.select_related("course"), pk=pk)
    action = request.POST.get("decision")
    if action not in {"agree", "disagree", "save_reason"}:
        return HttpResponseBadRequest("Unknown decision")
    saved = False
    if action == "save_reason":
        error = ""
        try:
            demo_tree.update_review_reason(term, request.user, row.pk,
                                           request.POST.get("reason", ""))
            saved = True
        except services.WorkflowError as exc:
            error = str(exc)
            if request.GET.get("reason_only") != "1":
                messages.error(request, error)
        if request.GET.get("reason_only") == "1":
            return render(request, "workflow/decision_reason_status.html", {"error": error})
    try:
        section_id = request.POST.get("section")
        if action == "agree" and section_id and (
            not section_id.isdecimal() or len(section_id) > 18
        ):
            raise services.WorkflowError("Choose a valid section.")
        if action != "save_reason":
            demo_tree.review(
                term, request.user, row.pk, agreed=action == "agree",
                section_id=int(section_id) if action == "agree" and section_id else None,
                drop_crn=request.POST.get("drop_crn", "") if action == "agree" else "",
                reason=request.POST.get("reason", ""),
            )
            saved = True
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    params = request.GET.copy()
    params["term"] = term.pk
    params["course"] = row.course.code
    if request.headers.get("HX-Request") == "true" and params.get("drawer") == "1":
        if saved:
            params["updated"] = "1"
        return redirect(reverse("workflow:request", args=[row.pk]) + "?" + params.urlencode())
    params.pop("drawer", None)
    return redirect(reverse("workflow:requests") + "?" + params.urlencode() + f"#request-{row.pk}")


@permission_needed("core.decide_request")
@require_POST
def decision(request, pk):
    item = get_object_or_404(
        Item.objects.select_related("plan__term", "request__student", "request__course"), pk=pk
    )
    term = term_for(request)
    if not term or item.plan.term_id != term.pk:
        raise Http404
    try:
        kind = request.POST.get("action")
        if kind == "revise":
            form = RevisionForm(request.POST, item=item)
            if not form.is_valid():
                messages.error(request, "Review the edit: " + str(form.errors.as_text()))
                return redirect(
                    reverse("workflow:request", args=[item.request_id])
                    + "?"
                    + request.GET.urlencode()
                )
            data = form.cleaned_data
            services.revise(
                item,
                request.user,
                data["section"],
                data["drop_section"],
                data["outcome"],
                data["reason"],
                data["priority"],
                data["eligibility_verified"],
                data["graduation_checked"],
                data["eligible"],
                data["major_exception_approved"],
            )
        elif kind == "approve":
            services.approve(item.plan, request.user, [item.pk])
        elif kind == "reject":
            services.reject(item, request.user, request.POST.get("reason", ""))
        else:
            return HttpResponseBadRequest("Unknown decision")
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Decision saved in the audit history.")
    if request.headers.get("HX-Request") == "true":
        response = redirect(
            reverse("workflow:request", args=[item.request_id])
            + "?"
            + request.GET.urlencode()
            + "&updated=1"
        )
        return response
    return redirect(url("requests", term))


@permission_needed("core.decide_request")
@require_POST
def bulk_approve(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    plan = services.latest_plan(term)
    try:
        if not plan:
            raise services.WorkflowError("Generate a plan first.")
        placement_ids = plan.items.filter(section__isnull=False).values("pk")
        services.approve(plan, request.user, item_ids=placement_ids)
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "All remaining valid placements approved.")
    return redirect(url("requests", term))


@permission_needed("core.export_data")
@require_GET
@never_cache
def emails(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    plan = services.latest_plan(term)
    offers = (
        Offer.objects.filter(item__plan=plan, active=True).select_related(
            "item__request__course",
            "item__request__student",
            "item__plan__term",
            "item__section",
            "item__drop_section__course",
        )
        if plan
        else []
    )
    drafts = [
        {
            "offer": offer,
            "body": communications.offer_text(
                offer.item, communications.offer_url(offer, request.build_absolute_uri("/"))
            ),
        }
        for offer in offers
    ]
    return render(
        request,
        "workflow/emails.html",
        {
            "term": term,
            "plan": plan,
            "drafts": drafts,
            "email_enabled": settings.WORKFLOW_EMAIL_ENABLED,
            "active_page": "solutions",
        },
    )


@permission_needed("core.decide_request")
@require_POST
def email_action(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    plan = services.latest_plan(term)
    kind = request.POST.get("action")
    try:
        if not plan:
            raise services.WorkflowError("Generate a plan first.")
        if kind == "prepare":
            communications.prepare(plan, request.user)
            messages.success(
                request, "Drafts prepared. Review every recipient and offer before sending."
            )
        elif kind in ("send", "remind"):
            if request.POST.get("confirmed") != "yes":
                raise services.WorkflowError("Confirm that the outgoing batch has been reviewed.")
            if not settings.WORKFLOW_EMAIL_ENABLED:
                raise services.WorkflowError("Email delivery is not configured.")
            deliver_offers.delay(
                plan.pk, request.user.pk, request.build_absolute_uri("/"), reminder=kind == "remind"
            )
            messages.success(request, "Reviewed batch queued. Check delivery status in Tracking.")
        else:
            return HttpResponseBadRequest("Unknown email action")
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    return redirect(url("emails", term))


@login_required
@never_cache
def offer(request, token):
    error, current = None, None
    try:
        current = communications.load_offer(token, request.user)
        if request.method == "POST":
            current = communications.respond(token, request.user, request.POST.get("reply"))
            messages.success(
                request, "Your response was recorded. Enrollment has not been changed."
            )
        elif request.method != "GET":
            return HttpResponseBadRequest("Unsupported method")
    except services.WorkflowError as exc:
        error = str(exc)
    return render(
        request,
        "workflow/offer.html",
        {"offer": current, "offer_error": error, "semester_selection": True},
        status=400 if error else 200,
    )


@permission_needed("core.view_request")
@never_cache
def tracking(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    from .history import render_archive

    archived = render_archive(request, term, "tracking")
    if archived is not None:
        return archived
    plan = services.latest_plan(term)
    rows = rows_for(request, term, plan)
    if request.GET.get("attention"):
        rows = [
            r
            for r in rows
            if r.registration
            in (
                "needs_review",
                "needs_attention",
                "conditions_not_met",
                "declined",
                "expired",
                "unverified",
            )
        ]
    return render(
        request,
        "workflow/tracking.html",
        {
            "term": term,
            "plan": plan,
            "rows": rows,
            "form": EnrollmentForm(),
            "active_page": "tracking",
            "batches": term.enrollment_batches.filter(confirmed_at__isnull=False).select_related(
                "actor"
            )[:30],
        },
    )


@permission_needed("core.upload_data")
@require_POST
def enrollment_upload(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    form = EnrollmentForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            batch = enrollment.preview(
                term, request.user, form.cleaned_data["file"], form.cleaned_data["complete"]
            )
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            return redirect(reverse("workflow:batch", args=[batch.pk]))
    else:
        messages.error(request, "Choose an enrollment file and its coverage.")
    return redirect(url("tracking", term))


@permission_needed("core.upload_data")
@never_cache
def batch_detail(request, pk):
    batch = get_object_or_404(EnrollmentBatch.objects.select_related("term", "actor"), pk=pk)
    if request.method == "POST":
        try:
            batch = enrollment.confirm(batch, request.user)
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Enrollment snapshot confirmed. No follow-up email was sent.")
            return redirect(url("tracking", batch.term))
    elif request.method != "GET":
        return HttpResponseBadRequest("Unsupported method")
    plan = batch.plan
    changes = []
    if batch.confirmed_at:
        for event in batch.verificationevent_set.select_related(
            "item__request__student", "item__request__course"
        ).order_by("pk"):
            changes.append(
                {
                    "item": event.item,
                    "before": labeled(event.previous),
                    "after": labeled(event.current),
                }
            )
    elif plan:
        for item in plan.items.filter(approval="approved").select_related(
            "request__student", "request__course", "section", "drop_section", "plan__term__workflow"
        ):
            changes.append(
                {
                    "item": item,
                    "before": labeled(item_state(item)),
                    "after": labeled(enrollment.compare(item, batch.snapshot, batch.complete)),
                }
            )
    return render(
        request,
        "workflow/batch.html",
        {"batch": batch, "changes": changes, "term": batch.term, "active_page": "tracking"},
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def batch_file(request, pk):
    batch = get_object_or_404(EnrollmentBatch, pk=pk)
    return FileResponse(batch.original_file.open("rb"), as_attachment=True, filename=batch.filename)


@permission_needed("core.generate_suggestions")
@never_cache
def semester_settings(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    if request.method == "GET" and services.setup_locked(term):
        if request.user.has_perm("core.upload_data"):
            return redirect("workflow:semester_settings_hub", pk=term.pk)
        return redirect(url("dashboard", term))
    setup, _ = Semester.objects.get_or_create(term=term)
    form = SemesterForm(request.POST or None, instance=setup)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            locked_term = Term.objects.select_for_update().get(pk=term.pk)
            if services.setup_locked(locked_term):
                raise PermissionDenied("Semester setup is complete and locked.")
            form.save()
            services.record(request.user, term, "semester_settings", evidence=setup.evidence)
            if plan := services.latest_plan(term):
                services.revalidate(plan)
        messages.success(request, "Semester settings and evidence saved.")
        return redirect(url("dashboard", term))
    return render(
        request,
        "workflow/settings.html",
        {
            "term": term,
            "form": form,
            "student_access": StudentAccess.objects.select_related("student", "user"),
            "active_page": "settings",
        },
    )


@permission_needed("core.export_data")
@require_GET
@never_cache
@transaction.atomic
def export(request):
    term = term_for(request)
    if not term:
        return HttpResponseBadRequest("Choose a semester.")
    kind = request.GET.get("format", "csv")
    if kind not in ("csv", "xlsx"):
        return HttpResponseBadRequest("Choose CSV or XLSX.")
    Term.objects.select_for_update().get(pk=term.pk)
    plan = services.latest_plan(term)
    header = [
        "request",
        "student",
        "course",
        "proposed_outcome",
        "original_proposal",
        "coordinator_approval",
        "section",
        "conditional_drop",
        "reason",
        "email",
        "student_reply",
        "registration_verification",
        "plan_version",
        "revision",
    ]
    values = []
    if plan:
        for item in plan.items.select_related(
            "request__student", "request__course", "section", "drop_section"
        ):
            offer = item.offers.filter(active=True, revision=item.revision).first()
            values.append(
                [
                    item.request_id,
                    item.request.student.pseudonym,
                    item.request.course.code,
                    item.outcome,
                    str(item.original),
                    item.approval,
                    item.section.crn if item.section else "",
                    item.drop_section.crn if item.drop_section else "",
                    item.reason,
                    offer.delivery if offer else "pending",
                    offer.reply if offer else "not_offered",
                    item_state(item),
                    plan.version,
                    item.revision,
                ]
            )
    if kind == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        writer = csv.writer(response)
        writer.writerow(header)
        writer.writerows([[csv_cell(v) for v in row] for row in values])
    else:
        book = Workbook()
        sheet = book.active
        sheet.append(header)
        for row in values:
            sheet.append(row)
            for cell in sheet[sheet.max_row]:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        stream = io.BytesIO()
        book.save(stream)
        book.close()
        response = HttpResponse(
            stream.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    ExportLog.objects.create(actor=request.user, term=term, file_format=kind, row_count=len(values))
    response["Content-Disposition"] = f'attachment; filename="capsis-{term.code}-workflow.{kind}"'
    return response


@permission_needed("core.export_data")
@require_GET
@never_cache
@transaction.atomic
def review_decisions_export(request):
    from .review_export import completed_rows, workbook_response

    term = term_for(request)
    if not term:
        return HttpResponseBadRequest("Choose a semester.")
    Term.objects.select_for_update().get(pk=term.pk)
    course = request.GET.get("course", "")
    rows, complete = completed_rows(
        term, course=course, request_type=request.GET.get("request_type", "capacity"))
    if not complete:
        return HttpResponse(
            "Finish reviewing every request before exporting decisions.", status=409)
    return workbook_response(term, request.user, rows, course=course)

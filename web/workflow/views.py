import csv
import io
from collections import Counter
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse, HttpResponseBadRequest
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

from . import communications, enrollment, services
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


def rows_for(request, term, plan):
    rows = list(
        term.requests.select_related("student", "course", "requested_section")
        .filter(**({"course__code": request.GET["course"]} if request.GET.get("course") else {}))
        .order_by("submitted_at", "pk")
    )
    items = {i.request_id: i for i in plan.items.select_related("section")} if plan else {}
    facts = {f.request_id: f for f in ReviewFacts.objects.filter(request__term=term)}
    for row in rows:
        row.item = items.get(row.pk)
        row.priority_label = facts[row.pk].priority if row.pk in facts else "Not assessed"
        row.outcome_label = row.item.get_outcome_display() if row.item else "Not analyzed"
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
    if request.GET.get("sort") == "student":
        rows.sort(key=lambda r: r.student.pseudonym)
    elif request.GET.get("sort") == "course":
        rows.sort(key=lambda r: r.course.code)
    elif request.GET.get("sort") == "priority":
        rows.sort(key=lambda r: -(facts[r.pk].priority if r.pk in facts else -1))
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
    plan = services.latest_plan(term)
    count = term.requests.count()
    unique = term.requests.values("student_id").distinct().count()
    phase = "Forms open" if setup.forms_open else "Ready for analysis"
    cards = []
    if plan:
        pending = plan.items.filter(approval="pending").exists()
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
        else:
            counts = Counter(item_state(item) for item in plan.items.filter(approval="approved"))
            for value, label in [
                ("resolved", "Resolved"),
                ("awaiting_response", "Awaiting Response"),
                ("awaiting_registration", "Awaiting Registration"),
            ]:
                cards.append(
                    {
                        "label": label,
                        "value": counts[value],
                        "url": url("tracking", term, registration=value),
                    }
                )
            attention = sum(
                counts[v]
                for v in [
                    "needs_review",
                    "needs_attention",
                    "conditions_not_met",
                    "declined",
                    "expired",
                    "unverified",
                ]
            )
            cards.append(
                {
                    "label": "Needs Attention",
                    "value": attention,
                    "url": url("tracking", term, attention="1"),
                }
            )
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
            "ready": not term.requests.exclude(
                course_id__in=services.CourseSeatBudget.objects.filter(term=term).values(
                    "course_id"
                )
            ).exists(),
            "label": "Course extra-seat budgets",
            "detail": "Set the department's budget for each course before finding a solution.",
            "action": url("requests", term),
            "action_label": "Set course budgets",
        },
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
        readiness_checks[0]["ready"] = checks[1][0]
        for check in readiness_checks:
            check["action"] = setup_url
            check["action_label"] = "Semester setup"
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
            "plan": plan,
            "phase": phase,
            "count": count,
            "students": unique,
            "cards": cards,
            "last_import": term.enrollment_batches.filter(confirmed_at__isnull=False).first(),
            "section_count": section_count,
            "readiness_checks": readiness_checks,
            "can_generate": data_ready and not setup.forms_open,
            "readiness_attention": [check for check in readiness_checks if not check["ready"]],
            "readiness_ready": sum(check["ready"] for check in readiness_checks),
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
    from .course_capacity import capacity_context, course_list

    if not request.GET.get("course"):
        return course_list(request, term)
    params = request.GET.copy()
    params["request_type"] = "all" if params.get("request_type") == "all" else "capacity"
    request.GET = params
    course_context = capacity_context(request, term)
    plan = services.latest_plan(term)
    rows = rows_for(request, term, plan)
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
    template = {
        "capacity-results": "workflow/requests_table.html",
        "course-capacity-panel": "workflow/course_capacity_panel.html",
    }.get(request.headers.get("HX-Target"), "workflow/requests.html")
    return render(
        request,
        template,
        {
            **course_context,
            "term": term,
            "plan": plan,
            "page": page,
            "tabs": tabs,
            "outcome": request.GET.get("outcome", ""),
            "filter_query": params.urlencode(),
            "query": request.GET,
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
                    "days": meeting.days or "TBA",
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


def profile_data(student, term, plan):
    roster = term.student_roster.filter(access__student=student).first()
    if roster:
        from copy import copy

        student = copy(student)
        student.major = roster.major
        student.class_code = roster.class_code
        student.class_level = roster.class_level
    from .department_schedules import student_sections

    current = student_sections(student, term)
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
        "current_schedule": schedule_rows(current, current_kinds),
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
        Request.objects.select_related("term", "student", "course", "requested_section"), pk=pk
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
        "item": item,
        "form": form,
        "seat_balance": services.seat_balances(term).get(item.section_id) if item else None,
        "previous": neighbor(-1),
        "next": neighbor(1),
        "active_page": "requests",
        "filter_query": params.urlencode(),
        **profile_data(row.student, term, plan),
    }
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
    plan = services.latest_plan(term)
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
    from .section_data import section_issues

    setup, _ = Semester.objects.get_or_create(term=term)
    can_generate = (
        not setup.forms_open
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
    return render(
        request,
        "workflow/solutions.html",
        {
            "term": term,
            "plan": plan,
            "active_page": "solutions",
            "items": items,
            "stale_plan": stale_plan,
            "can_generate": can_generate,
            "audits": Audit.objects.filter(term=term).select_related("actor")[:15],
        },
    )


@permission_needed("core.generate_suggestions")
@require_POST
def action(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    kind = request.POST.get("action")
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
    else:
        messages.success(request, "Semester workflow updated.")
    return redirect(url("solutions" if kind in ("generate", "revalidate") else "dashboard", term))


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
    return redirect(url("solutions", term))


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
        services.approve(plan, request.user)
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "All remaining valid decisions approved.")
    return redirect(url("solutions", term))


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
    setup, _ = Semester.objects.get_or_create(term=term)
    form = SemesterForm(request.POST or None, instance=setup)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            Term.objects.select_for_update().get(pk=term.pk)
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

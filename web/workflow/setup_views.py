"""Department setup and authenticated, semester-scoped student intake."""

import csv
import io
import secrets
from copy import deepcopy
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import permission_needed
from core.models import Course, Request, Term

from . import services, setup_data
from .history_models import HistoricalBatch
from .intake_defaults import default_schema
from .intake_inventory import section_options
from .models import CourseSeatBudget, Semester
from .setup_forms import IntakeSettingsForm, NewSemesterForm, StudentRequestForm
from .setup_models import SemesterPreset, SemesterRoom, SemesterSetup, StudentSubmission


def location(term, initial=False):
    return reverse(
        "workflow:semester_onboarding" if initial else "workflow:semester_setup", args=[term.pk]
    )


def snapshot(term):
    setup = SemesterSetup.objects.filter(term=term).first()
    rooms = list(term.setup_rooms.values("room", "capacity", "status"))
    if not rooms:
        # Historical tightest-room limits are suggestions, requiring confirmation.
        candidates = {}
        for s in term.sections.select_related("headroom"):
            if s.room and s.room_capacity is not None:
                candidates.setdefault(s.room, []).append(s.room_capacity)
        rooms = [
            {"room": room, "capacity": min(caps), "status": "uncertain"}
            for room, caps in sorted(candidates.items())
        ]
    return {
        "form_title": setup.form_title if setup else "Course request",
        "instructions": setup.instructions if setup else "",
        "request_types": setup.request_types if setup else list(Request.ErrorType.values),
        "form_schema": deepcopy(setup.form_schema) if setup else {},
        "rooms": rooms,
        "budgets": list(
            CourseSeatBudget.objects.filter(term=term).values("course_id", "seats", "pool_key")
        ),
    }


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def create(request):
    form = NewSemesterForm(request.POST or None, initial={"year": timezone.localdate().year})
    if request.method == "GET" and request.GET.get("source") in dict(form.fields["source"].choices):
        form.initial["source"] = request.GET["source"]
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                source = form.cleaned_data["source"]
                preset = None
                values = {
                    "form_title": "Course request",
                    "instructions": "",
                    "request_types": list(Request.ErrorType.values),
                    "form_schema": default_schema(),
                    "rooms": [],
                    "budgets": [],
                }
                if source.startswith("p:"):
                    preset = SemesterPreset.objects.select_for_update().get(pk=source[2:])
                    values = {k: deepcopy(getattr(preset, k)) for k in values}
                elif source.startswith("t:"):
                    values = snapshot(get_object_or_404(Term, pk=source[2:]))
                values["form_schema"]["department_schedules"] = True
                term = Term.objects.create(
                    code=form.cleaned_data["code"],
                    name=form.cleaned_data["name"],
                    term_type=form.cleaned_data["season"],
                )
                Semester.objects.create(term=term, forms_open=False)
                SemesterSetup.objects.create(
                    term=term,
                    preset=preset,
                    onboarding_complete=False,
                    **{
                        k: values[k]
                        for k in ("form_title", "instructions", "request_types", "form_schema")
                    },
                )
                for room in values["rooms"]:
                    SemesterRoom.objects.create(term=term, **room)
                for budget in values["budgets"]:
                    if Course.objects.filter(pk=budget["course_id"]).exists():
                        CourseSeatBudget.objects.create(term=term, **budget)
                services.record(request.user, term, "semester_created", source=source)
            messages.success(
                request, "Semester created. Review its setup before opening the request form."
            )
            return redirect(location(term, initial=True))
        except IntegrityError:
            form.add_error(None, "This semester already exists. Select it from the semester page.")
    return render(
        request, "workflow/semester_create.html", {"form": form, "semester_selection": True}
    )


def guard(term):
    if HistoricalBatch.objects.filter(term=term, active=True).exists():
        raise PermissionDenied("Imported semester history is read-only.")
    return get_object_or_404(SemesterSetup, term=term)


def mutable(term, semester):
    if semester.forms_open:
        raise ValidationError("Close the student form before changing semester data.")
    if term.plans.exists():
        raise ValidationError(
            "A solution has already been generated. Use the review workflow to "
            "change its data safely."
        )


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request, pk, initial=False):
    term = get_object_or_404(Term, pk=pk)
    setup = guard(term)
    if request.method == "GET" and not initial and not setup.onboarding_complete:
        target = location(term, initial=True)
        step = request.GET.get("step")
        if step in {"catalog", "form", "capacity", "review"}:
            target += f"?step={step}"
        return redirect(target)
    semester = Semester.objects.get(term=term)
    form_initial = {k: getattr(setup, k) for k in ("form_title", "instructions", "request_types")}
    form_initial.update(
        {k: getattr(semester, k) for k in ("opens_at", "closes_at", "registration_deadline")}
    )
    form = IntakeSettingsForm(initial=form_initial)
    preview = request.session.get(f"semester_preview_{pk}")
    if request.method == "POST":
        try:
            with transaction.atomic():
                term = Term.objects.select_for_update().get(pk=pk)
                setup = guard(term)
                semester = Semester.objects.get(term=term)
                action = request.POST.get("action")
                if action == "settings":
                    form = IntakeSettingsForm(request.POST)
                    if not form.is_valid():
                        raise ValidationError("Check the form settings below.")
                    mutable(term, semester)
                    for k in ("form_title", "instructions", "request_types"):
                        setattr(setup, k, form.cleaned_data[k])
                    for k in ("opens_at", "closes_at", "registration_deadline"):
                        setattr(semester, k, form.cleaned_data[k])
                    setup.save()
                    semester.save()
                elif action == "preview":
                    mutable(term, semester)
                    upload = request.FILES.get("file")
                    if not upload or upload.size > 2 * 1024 * 1024:
                        raise ValidationError("Choose a CSV file smaller than 2 MB.")
                    kind = request.POST.get("kind")
                    rows = setup_data.parse_file(kind, upload.read(2 * 1024 * 1024 + 1), term)
                    preview = {
                        "kind": kind,
                        "rows": rows,
                        "token": secrets.token_urlsafe(24),
                        "fingerprint": setup_data.fingerprint(term),
                        "at": timezone.now().isoformat(),
                    }
                    request.session[f"semester_preview_{pk}"] = preview
                    return redirect(location(term, initial) + "#import-preview")
                elif action == "confirm":
                    mutable(term, semester)
                    if not preview or not secrets.compare_digest(
                        request.POST.get("token", ""), preview["token"]
                    ):
                        raise ValidationError("Preview the file again before confirming.")
                    if timezone.now() - timezone.datetime.fromisoformat(preview["at"]) > timedelta(
                        minutes=15
                    ) or preview["fingerprint"] != setup_data.fingerprint(term):
                        request.session.pop(f"semester_preview_{pk}", None)
                        raise ValidationError(
                            "The preview expired or semester data changed. Upload the file again."
                        )
                    setup_data.validate_rows(preview["kind"], preview["rows"], term)
                    setup_data.apply_rows(preview["kind"], preview["rows"], term)
                    services.record(
                        request.user,
                        term,
                        "semester_file",
                        kind=preview["kind"],
                        rows=len(preview["rows"]),
                    )
                    request.session.pop(f"semester_preview_{pk}", None)
                elif action == "discard":
                    request.session.pop(f"semester_preview_{pk}", None)
                elif action == "room":
                    mutable(term, semester)
                    room = get_object_or_404(
                        SemesterRoom, term=term, pk=request.POST.get("room_id")
                    )
                    rows = [
                        {
                            "room": room.room,
                            "capacity": request.POST.get("capacity", ""),
                            "status": request.POST.get("status", ""),
                        }
                    ]
                    setup_data.validate_rows("rooms", rows, term)
                    setup_data.apply_rows("rooms", rows, term)
                    services.record(request.user, term, "setup_room", room=room.room)
                elif action == "budget":
                    mutable(term, semester)
                    course = get_object_or_404(
                        Course.objects.filter(
                            Q(sections__term=term) | Q(courseseatbudget__term=term)
                        ).distinct(),
                        pk=request.POST.get("course_id"),
                    )
                    budget = CourseSeatBudget.objects.filter(term=term, course=course).first()
                    family = (
                        CourseSeatBudget.objects.filter(
                            term=term, pool_key=budget.pool_key
                        ).select_related("course")
                        if budget and budget.pool_key
                        else []
                    )
                    rows = [
                        {
                            "course": b.course.code,
                            "extra_seats": request.POST.get("seats", ""),
                            "budget_group": b.pool_key,
                        }
                        for b in family
                    ]
                    if not rows:
                        rows = [
                            {
                                "course": course.code,
                                "extra_seats": request.POST.get("seats", ""),
                                "budget_group": "",
                            }
                        ]
                    setup_data.validate_rows("budgets", rows, term)
                    setup_data.apply_rows("budgets", rows, term)
                    services.record(request.user, term, "setup_budget", course=course.code)
                elif action == "preset":
                    name = request.POST.get("preset_name", "").strip()
                    if not 1 <= len(name) <= 80:
                        raise ValidationError("Give this preset a name of up to 80 characters.")
                    values = snapshot(term)
                    if request.POST.get("usual"):
                        SemesterPreset.objects.filter(is_default=True).update(is_default=False)
                    preset, _ = SemesterPreset.objects.update_or_create(
                        name=name,
                        defaults={**values, "is_default": bool(request.POST.get("usual"))},
                    )
                    setup.preset = preset
                    setup.save(update_fields=["preset"])
                elif action == "finish_setup":
                    from .semester_progress import onboarding_progress

                    connection = getattr(
                        term,
                        "google_intake" if setup.intake_provider == "google_app" else "google_form",
                        None,
                    )
                    state = onboarding_progress(
                        term, setup, semester, setup_data.setup_checks(term), connection
                    )
                    if not setup.onboarding_complete and not state["initial_ready"]:
                        raise ValidationError(
                            "Complete the setup checks before opening the Dashboard."
                        )
                    if not setup.onboarding_complete:
                        setup.onboarding_complete = True
                        setup.save(update_fields=["onboarding_complete"])
                        services.record(request.user, term, "semester_onboarding_completed")
                    return redirect(reverse("workflow:dashboard") + f"?term={pk}")
                elif action in ("open", "close"):
                    if setup.intake_provider == "google_app":
                        from .google_intake import set_accepting

                        connection = getattr(term, "google_intake", None)
                        if not connection:
                            raise ValueError("Connect the Google-hosted student form first.")
                        set_accepting(connection, action == "open", request.user)
                        return redirect("workflow:google_intake", pk=pk)
                    if setup.intake_provider == "google":
                        from .google_client import GoogleError
                        from .google_forms import set_accepting
                        from .google_models import GoogleFormConnection

                        connection = GoogleFormConnection.objects.filter(term=term).first()
                        if not connection:
                            raise GoogleError("Connect the Google form first.")
                        set_accepting(connection, action == "open", request.user)
                        messages.success(request, "Google form collection updated.")
                        return redirect(reverse("workflow:google_form", args=[pk]))
                    if action == "open":
                        if (
                            not all(ready for ready, _, _ in setup_data.setup_checks(term))
                            or not setup.request_types
                        ):
                            raise ValidationError(
                                "Complete the setup checklist before opening the form."
                            )
                        if term.plans.exists():
                            raise ValidationError(
                                "This semester already has a solution; collect new "
                                "requests through a new semester."
                            )
                        if semester.closes_at and semester.closes_at <= timezone.now():
                            raise ValidationError(
                                "Choose a future closing time before opening the form."
                            )
                        setup.published = True
                        setup.save(update_fields=["published"])
                    semester.forms_open = action == "open"
                    semester.save(update_fields=["forms_open"])
                    services.record(request.user, term, "student_form_" + action)
                else:
                    return HttpResponseBadRequest("Unknown setup action.")
            messages.success(
                request,
                "Saved."
                if action not in ("open", "close")
                else f"Student form {'opened' if action == 'open' else 'closed'}.",
            )
            step = {
                "room": "capacity",
                "budget": "capacity",
                "preset": "capacity",
                "settings": "form",
                "open": "collect",
                "close": "collect",
            }.get(
                action,
                "capacity" if preview and preview["kind"] in {"rooms", "budgets"} else "catalog",
            )
            if initial:
                if action == "room" or (preview and preview["kind"] == "rooms"):
                    step = "rooms"
                elif action == "preset":
                    step = "review"
            return redirect(location(term, initial) + f"?step={step}")
        except (ValidationError, ValueError) as exc:
            messages.error(
                request, " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc)
            )
        except IntegrityError:
            messages.error(
                request, "A conflicting record was saved. Refresh and preview the file again."
            )
    preview = request.session.get(f"semester_preview_{pk}")
    checks = setup_data.setup_checks(term)
    has_plan = term.plans.exists()
    google_connection = getattr(
        term, "google_intake" if setup.intake_provider == "google_app" else "google_form", None
    )
    from .semester_progress import onboarding_progress, progress

    selected_step = (
        "collect" if request.POST.get("action") == "settings" else request.GET.get("step")
    )
    build_progress = onboarding_progress if initial else progress
    navigation = build_progress(term, setup, semester, checks, google_connection, selected_step)
    budgets_by_course = {
        b.course_id: b for b in CourseSeatBudget.objects.filter(term=term).select_related("course")
    }
    budget_rows = [
        {
            "course": course,
            "course_id": course.pk,
            "seats": budgets_by_course[course.pk].seats if course.pk in budgets_by_course else "",
            "pool_key": budgets_by_course[course.pk].pool_key
            if course.pk in budgets_by_course
            else "",
        }
        for course in Course.objects.filter(Q(sections__term=term) | Q(courseseatbudget__term=term))
        .distinct()
        .order_by("code")
    ]
    return render(
        request,
        "workflow/semester_onboarding.html" if initial else "workflow/semester_setup.html",
        {
            **navigation,
            "onboarding": initial,
            "term": term,
            "setup": setup,
            "semester": semester,
            "form": form,
            "checks": [{"ready": a, "title": b, "detail": c} for a, b, c in checks],
            "can_open": all(ready for ready, _, _ in checks)
            and bool(setup.request_types)
            and not has_plan
            and (not semester.closes_at or semester.closes_at > timezone.now()),
            "files": [
                {"kind": k, "label": k.title(), "guide": setup_data.GUIDANCE[k]}
                for k in setup_data.HEADERS
                if not (
                    setup.form_schema.get("department_schedules") and k in {"students", "schedules"}
                )
            ],
            "preview": {**preview, "display": preview["rows"][:8], "count": len(preview["rows"])}
            if preview
            else None,
            "student_url": (
                (google_connection.responder_url if google_connection else "")
                if setup.intake_provider in ("google", "google_app")
                else request.build_absolute_uri(reverse("workflow:student_intake", args=[pk]))
            ),
            "rooms": term.setup_rooms.all(),
            "budgets": budget_rows,
            "editable": not semester.forms_open and not has_plan,
        },
    )


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def onboarding(request, pk):
    return workspace(request, pk, initial=True)


@permission_needed("core.upload_data")
@require_GET
@never_cache
def template(request, pk, kind):
    term = get_object_or_404(Term, pk=pk)
    guard(term)
    if kind not in setup_data.HEADERS:
        return HttpResponseBadRequest("Unknown template.")
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(setup_data.HEADERS[kind])

    def write_rows(rows):
        for row in rows:
            writer.writerow(
                [
                    "'" + value
                    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                    else value
                    for value in row
                ]
            )

    if kind == "rooms":
        write_rows(term.setup_rooms.values_list("room", "capacity", "status"))
        from .models import Meeting

        known = set(term.setup_rooms.values_list("room", flat=True))
        synced = set(term.sections.exclude(room="").values_list("room", flat=True))
        synced.update(
            Meeting.objects.filter(section__term=term)
            .exclude(room="")
            .values_list("room", flat=True)
        )
        write_rows((room, "", "uncertain") for room in sorted(synced - known))
    elif kind == "budgets":
        write_rows(
            CourseSeatBudget.objects.filter(term=term).values_list(
                "course__code", "seats", "pool_key"
            )
        )
        existing = CourseSeatBudget.objects.filter(term=term).values_list("course_id", flat=True)
        write_rows(
            (code, "", "")
            for code in Course.objects.filter(sections__term=term)
            .exclude(pk__in=existing)
            .values_list("code", flat=True)
            .distinct()
            .order_by("code")
        )
    elif kind in ("sections", "meetings"):

        def clock(value):
            return f"{value // 60:02d}:{value % 60:02d}" if value is not None else ""

        if kind == "sections":
            write_rows(
                (
                    s.course.code,
                    s.crn,
                    s.number,
                    s.capacity,
                    s.headroom.enrolled if hasattr(s, "headroom") else "",
                    s.room,
                    s.days,
                    clock(s.start_minute),
                    clock(s.end_minute),
                    s.instructor,
                )
                for s in term.sections.select_related("course", "headroom")
            )
        else:
            from .models import Meeting

            write_rows(
                (m.section.crn, m.kind, m.room, m.days, clock(m.start_minute), clock(m.end_minute))
                for m in Meeting.objects.filter(section__term=term).select_related("section")
            )
    elif kind == "students":
        write_rows(
            (s.access.user.username, s.major, s.class_code)
            for s in term.student_roster.select_related("access__user")
        )
    elif kind == "schedules":
        for s in term.student_roster.select_related("access__user", "access__student"):
            crns = list(
                s.access.student.current_sections.filter(term=term).values_list("crn", flat=True)
            )
            if crns or s.schedule_confirmed:
                write_rows((s.access.user.username, crn) for crn in (crns or [""]))
    content = out.getvalue()
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{term.code}-{kind}.csv"'
    return response


@login_required
@require_http_methods(["GET", "POST"])
@never_cache
def student_intake(request, pk):
    term = get_object_or_404(Term, pk=pk)
    setup = guard(term)
    if setup.intake_provider in ("google", "google_app"):
        if request.method == "POST":
            return HttpResponseBadRequest(
                "Submit this semester's requests through Google Forms. Nothing was saved here."
            )
        connection = getattr(
            term, "google_intake" if setup.intake_provider == "google_app" else "google_form", None
        )
        if connection and connection.responder_url:
            return redirect(connection.responder_url)
        return render(
            request,
            "workflow/google_intake_pending.html",
            {"term": term, "semester_selection": True},
        )
    roster = (
        term.student_roster.select_related("access__student")
        .filter(access__user=request.user)
        .first()
    )
    if not roster:
        raise PermissionDenied(
            "Your university account is not linked for this semester. Contact the department."
        )
    semester = Semester.objects.get(term=term)

    def accepting(s):
        now = timezone.now()
        return (
            setup.published
            and s.forms_open
            and (not s.opens_at or s.opens_at <= now)
            and (not s.closes_at or now < s.closes_at)
        )

    form = StudentRequestForm(request.POST or None, term=term, setup=setup)
    if request.method == "POST":
        with transaction.atomic():
            Term.objects.select_for_update().get(pk=pk)
            setup = guard(term)
            semester.refresh_from_db()
            form = StudentRequestForm(request.POST, term=term, setup=setup)
            if not accepting(semester):
                form.add_error(None, "The request form is closed. No request was submitted.")
            elif form.is_valid():
                student = roster.access.student
                submission, created = Request.objects.get_or_create(
                    term=term,
                    student=student,
                    course=form.cleaned_data["course"],
                    defaults={
                        "requested_section": form.cleaned_data.get("requested_section"),
                        "error_type": form.cleaned_data["error_type"],
                        "has_petition": form.cleaned_data.get("has_petition", False),
                        "submitted_at": timezone.now(),
                    },
                )
                if created:
                    from .intake_schema import submission_answers

                    StudentSubmission.objects.create(
                        request=submission,
                        user=request.user,
                        reason=form.cleaned_data.get("reason", ""),
                        answers=submission_answers(form, setup.form_schema),
                    )
                    messages.success(
                        request,
                        "Request received. The department will review it; no seat "
                        "has been assigned yet.",
                    )
                else:
                    messages.info(
                        request, "You already have a request for this course. It is listed below."
                    )
                return redirect(reverse("workflow:student_intake", args=[pk]))
    return render(
        request,
        "workflow/student_intake.html",
        {
            "term": term,
            "setup": setup,
            "form": form,
            "accepting": accepting(semester),
            "roster": roster,
            "semester_selection": True,
            "submissions": Request.objects.filter(
                term=term, student=roster.access.student
            ).select_related("course", "requested_section"),
            "section_options": section_options(term),
        },
    )

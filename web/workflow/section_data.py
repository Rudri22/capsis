"""Actionable section checks and explicitly previewed corrections to existing sections."""

import csv
import io
import re
import secrets
import time

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from openpyxl import Workbook

from accounts.decorators import permission_needed
from core.imports import HEADERS, read_file, validate
from core.models import Section, Term

from . import services
from .models import SectionRestriction
from .views import term_for, url

PREVIEW_KEY = "section_correction_preview"


def section_issues(section):
    from .setup_models import SemesterSetup

    if SemesterSetup.objects.filter(term_id=section.term_id).exists():
        from .setup_data import section_ready

        if not section_ready(section):
            return ["Review room limits and section meetings in Semester setup."]
    source = services.snapshot(section)
    if source and source.resources is not None:
        # TBA/research sections and source-declared uncertain/overfull rooms have no
        # allocatable seats; they are not missing classroom fields to invent.
        if source.resources and not services.known_time(section):
            return ["Meeting days or times are missing or invalid."]
        return []
    issues = []
    if section.capacity is None:
        issues.append("Section capacity is missing.")
    if section.room_capacity is None:
        issues.append("Room capacity is missing.")
    if (
        section.capacity is not None
        and section.room_capacity is not None
        and section.capacity > section.room_capacity
    ):
        issues.append("Section capacity exceeds room capacity.")
    if not services.known_time(section):
        issues.append("Meeting days or times are missing or invalid.")
    limit = services.section_limit(section)
    if limit is not None and section.enrolled_students.count() > limit:
        issues.append("Current enrollment exceeds the authorized section or room limit.")
    return issues


def correction_rows(source, term):
    rows = validate(source, "sections", term, corrections=True)
    balances = services.seat_balances(term)
    for row in rows:
        data = row["data"]
        for name in ("capacity", "room_capacity"):
            if data.get(name) is None:
                row["errors"].append(f"{name}: Required before a section can be checked.")
        if not data.get("days") or data.get("start_minute") is None:
            row["errors"].append("Meeting days and times are required.")
        existing = term.sections.filter(crn=data.get("crn")).first()
        if existing and data.get("capacity") is not None and data.get("room_capacity") is not None:
            balance = balances[existing.pk]
            baseline_used = max(0, (balance["enrolled"] or 0) - data["capacity"])
            if baseline_used + balance["approved"] > max(
                0, data["room_capacity"] - data["capacity"]
            ):
                row["errors"].append(
                    "Withdraw approved reserve placements before reducing the reserve below them."
                )
    return rows


@permission_needed("core.upload_data")
@never_cache
@require_http_methods(["GET", "POST"])
@transaction.atomic
def workspace(request):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    if request.method == "POST":
        term = Term.objects.select_for_update().get(pk=term.pk)
    if services.setup_locked(term):
        if request.method == "POST":
            raise PermissionDenied("Semester setup is complete and locked.")
        return redirect("workflow:semester_settings_hub", pk=term.pk)
    rows, preview, error = None, None, None
    editing_section = None
    if request.method == "POST":
        kind = request.POST.get("action")
        if kind == "restriction":
            with transaction.atomic():
                Term.objects.select_for_update().get(pk=term.pk)
                section_id = request.POST.get("section", "")
                if not section_id.isdecimal():
                    raise Http404
                section = term.sections.filter(pk=section_id).first()
                if not section:
                    raise Http404
                if (
                    request.GET.get("return_to") == "course"
                    and not term.sections.filter(
                        course__code=request.GET.get("course"),
                        course_id__in=services.course_family(term, section.course_id),
                    ).exists()
                ):
                    raise Http404
                blocked = request.POST.get("closed") == "on"
                existing = getattr(section, "workflow_restriction", None)
                major_value = (
                    request.POST.get(
                        "allowed_majors", ",".join(existing.allowed_majors) if existing else ""
                    )
                    .upper()
                    .strip()
                )
                majors = list(dict.fromkeys(v for v in re.split(r"[,\s]+", major_value) if v))
                reason = request.POST.get("reason", "").strip()[:500]
                room = request.POST.get("room_name", section.room).strip()
                if len(major_value) > 200 or any(
                    not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", v) for v in majors
                ):
                    error = "Enter comma-separated major codes, such as CCE, ECE, CSE."
                elif len(room) > 40:
                    error = "Room name must be 40 characters or fewer."
                elif blocked and not reason:
                    error = "Explain why the section cannot accept additional students."
                else:
                    SectionRestriction.objects.update_or_create(
                        section=section,
                        defaults={
                            "no_additional_students": blocked,
                            "reason": reason,
                            "allowed_majors": majors,
                        },
                    )
                    previous_room = section.room
                    if room != section.room:
                        section.room = room
                        section.save(update_fields=["room"])
                    services.record(
                        request.user,
                        term,
                        "section_restriction",
                        room_before=previous_room,
                        room=room,
                        section=section.pk,
                        closed=blocked,
                        reason=reason,
                        allowed_majors=majors,
                    )
                    messages.success(
                        request, "Section details saved. Regenerate any existing plan."
                    )
                    if request.GET.get("return_to") == "course":
                        return redirect(
                            url(
                                "requests",
                                term,
                                course=section.course.code,
                                request_type="all"
                                if request.GET.get("request_type") == "all"
                                else "capacity",
                            )
                        )
                    return redirect(url("section_data", term))
            if error and request.GET.get("return_to") == "course":
                messages.error(request, error)
                return redirect(
                    url(
                        "requests",
                        term,
                        course=section.course.code,
                        request_type="all"
                        if request.GET.get("request_type") == "all"
                        else "capacity",
                    )
                )
        elif kind in ("preview", "edit"):
            request.session.pop(PREVIEW_KEY, None)
            try:
                if kind == "edit":
                    section_id = request.POST.get("section", "")
                    if not section_id.isdecimal():
                        raise Http404
                    editing_section = term.sections.filter(pk=section_id).first()
                    if not editing_section:
                        raise Http404
                    values = {
                        "term": term.code,
                        "course": editing_section.course.code,
                        "crn": editing_section.crn,
                        "section": editing_section.number,
                        "instructor": editing_section.instructor,
                    }
                    for name in ("capacity", "room_capacity", "days", "start_time", "end_time"):
                        values[name] = request.POST.get(name, "").strip()
                    source = {
                        "headers": HEADERS["sections"],
                        "records": [
                            {"number": 1, "cells": [str(values[k]) for k in HEADERS["sections"]]}
                        ],
                    }
                else:
                    if "file" not in request.FILES:
                        raise ValidationError("Choose a CSV or XLSX file.")
                    source = read_file(request.FILES["file"], "sections")
                rows = correction_rows(source, term)
            except ValidationError as exc:
                error = "; ".join(exc.messages)
            else:
                if not any(r["errors"] for r in rows):
                    preview = {
                        "term": term.pk,
                        "source": source,
                        "created": time.time(),
                        "token": secrets.token_urlsafe(24),
                        "digest": services.source_digest(term),
                    }
                    request.session[PREVIEW_KEY] = preview
        elif kind == "confirm":
            preview = request.session.get(PREVIEW_KEY)
            if (
                not preview
                or preview["term"] != term.pk
                or time.time() - preview["created"] > 900
                or not secrets.compare_digest(preview["token"], request.POST.get("token", ""))
            ):
                error = "Preview expired. Upload the corrected file again."
                preview = None
            else:
                with transaction.atomic():
                    Term.objects.select_for_update().get(pk=term.pk)
                    rows = correction_rows(preview["source"], term)
                    if services.source_digest(term) != preview["digest"] or any(
                        r["errors"] for r in rows
                    ):
                        error = (
                            "Data changed after preview. Upload a new preview; nothing was saved."
                        )
                        request.session.pop(PREVIEW_KEY, None)
                        preview = None
                    else:
                        for row in rows:
                            data = row["data"]
                            section = Section.objects.select_for_update().get(
                                term=term, crn=data["crn"]
                            )
                            fields = (
                                "capacity",
                                "room_capacity",
                                "days",
                                "start_minute",
                                "end_minute",
                                "instructor",
                            )
                            before = {key: getattr(section, key) for key in fields}
                            for key in fields:
                                setattr(section, key, data[key])
                            section.save(update_fields=fields)
                            services.record(
                                request.user,
                                term,
                                "correct_section_data",
                                section=section.pk,
                                before=before,
                                after={key: data[key] for key in fields},
                            )
                        request.session.pop(PREVIEW_KEY, None)
                        messages.success(
                            request, "Section corrections saved. Regenerate any existing plan."
                        )
                        return redirect(url("section_data", term))
        else:
            error = "Choose a section-data action."
    sections = list(
        term.sections.select_related("course", "workflow_restriction").prefetch_related(
            "meetings", "enrolled_students"
        )
    )
    balances = services.seat_balances(term)
    for section in sections:
        section.balance = balances[section.pk]
        section.issues = section_issues(section)
        section.capacity_needs_fixing = (
            section.capacity is None
            or section.room_capacity is None
            or section.capacity > section.room_capacity
            or section.enrolled_students.count() > section.room_capacity
        )
        section.time_needs_fixing = not services.known_time(section)
        section.start_clock = clock(section.start_minute)
        section.end_clock = clock(section.end_minute)
        section.edit_values = (
            request.POST if editing_section and editing_section.pk == section.pk else None
        )
    needs_fixing = [section for section in sections if section.issues]
    if rows:
        for row in rows:
            row["start_clock"] = clock(row["data"].get("start_minute"))
            row["end_clock"] = clock(row["data"].get("end_minute"))
    return render(
        request,
        "workflow/section_data.html",
        {
            "term": term,
            "sections": sections,
            "needs_fixing": needs_fixing,
            "checked_count": len(sections) - len(needs_fixing),
            "rows": rows,
            "preview": preview,
            "error": error,
            "active_page": "settings",
        },
    )


def clock(value):
    return f"{value//60:02}:{value%60:02}" if value is not None else ""


@permission_needed("core.upload_data")
@require_GET
@never_cache
def template(request, extension):
    term = term_for(request)
    if not term:
        return redirect("core:home")
    if extension not in ("csv", "xlsx"):
        raise Http404
    values = [HEADERS["sections"]]
    for section in term.sections.select_related("course"):

        def clock(value):
            return f"{value//60:02}:{value%60:02}" if value is not None else ""

        values.append(
            [
                term.code,
                section.course.code,
                section.crn,
                section.number,
                section.days,
                clock(section.start_minute),
                clock(section.end_minute),
                section.capacity if section.capacity is not None else "",
                section.room_capacity if section.room_capacity is not None else "",
                section.instructor,
            ]
        )
    if extension == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        writer = csv.writer(response)
        # Keep exported spreadsheet text literal, including instructor names.
        from core.reporting import csv_cell

        writer.writerows([[csv_cell(value) for value in row] for row in values])
    else:
        book = Workbook()
        sheet = book.active
        sheet.title = "Sections"
        for row in values:
            sheet.append(row)
        for row in sheet:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        sheet.freeze_panes = "A2"
        output = io.BytesIO()
        book.save(output)
        response = HttpResponse(
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    response["Content-Disposition"] = (
        f'attachment; filename="section-corrections-{term.code}.{extension}"'
    )
    return response

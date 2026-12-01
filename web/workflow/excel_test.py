"""Import an editable Excel fixture into a fresh local test semester."""

import csv
import io
import re
from datetime import time
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from zoneinfo import ZoneInfo

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from accounts.decorators import permission_needed
from core.models import Request, Student, Term

from . import department_schedules, resis, services, setup_data
from .models import Semester
from .setup_models import SemesterSetup, StudentSubmission
from .views import url

HEADERS = {
    "Catalog": [
        "course",
        "crn",
        "section",
        "public_limit",
        "enrolled",
        "room",
        "days",
        "start_time",
        "end_time",
    ],
    "Rooms": setup_data.HEADERS["rooms"],
    "Allowances": setup_data.HEADERS["budgets"],
    "Requests": ["student_id", "major", "class", "course", "requested_crn", "petition"],
    "Registrations": ["student_id", "crn"],
}
CLASSES = {"E1": 1, "E2": 2, "E3": 3, "E4": 4, "GR": 5, "PhD": 6}


def value(cell):
    return cell.strftime("%H:%M") if isinstance(cell, time) else department_schedules.scalar(cell)


def read_workbook(raw):
    if len(raw) > 2_000_000:
        raise ValidationError("Choose an Excel test workbook under 2 MB.")
    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            if sum(member.file_size for member in archive.infolist()) > 20_000_000:
                raise ValidationError("The expanded Excel workbook is too large.")
        workbook = load_workbook(io.BytesIO(raw), read_only=True)
        try:
            sheets = {}
            for name, headers in HEADERS.items():
                if name not in workbook.sheetnames:
                    raise ValidationError(f"Include the {name} sheet.")
                sheet = workbook[name]
                rows = sheet.iter_rows(max_col=len(headers), values_only=False)
                first = next(rows, ())
                if [value(cell.value) for cell in first] != headers:
                    raise ValidationError(f"Keep the original column headings on {name}.")
                records = []
                for index, cells in enumerate(rows, 2):
                    if index > 1001:
                        raise ValidationError(f"{name} accepts up to 1,000 rows.")
                    row = [value(cell.value) for cell in cells]
                    if any(row):
                        if any(cell.data_type == "f" for cell in cells) or any(
                            len(item) > 200 for item in row
                        ):
                            raise ValidationError(f"{name}, row {index}. Use plain values.")
                        records.append(dict(zip(headers, row, strict=True)))
                if not records:
                    raise ValidationError(f"Add at least one row to {name}.")
                sheets[name] = records
            return sheets
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, OSError, ParseError, ValueError) as exc:
        raise ValidationError("Choose a readable .xlsx test workbook.") from exc


def catalog_payload(rows, year, now):
    courses = {}
    for index, row in enumerate(rows, 2):
        try:
            subject, number = row["course"].split(" ")
            crn = row["crn"]
            if crn in courses:
                raise ValueError("Use one row per CRN.")
            setup_data.slot(row)
            public = setup_data.integer(row["public_limit"], "Public limit")
            enrolled = setup_data.integer(row["enrolled"], "Enrollment")
        except ValueError as exc:
            raise ValidationError(f"Catalog, row {index}. {exc}") from exc
        courses[crn] = {
            "crn": crn,
            "subject": subject,
            "num": number,
            "section": row["section"],
            "title": "",
            "mainProf": "",
            "seats": {"capacity": str(public), "reserved": str(enrolled)},
            "sessions": [
                {
                    "days": row["days"],
                    "start": row["start_time"],
                    "end": row["end_time"],
                    "location": row["room"],
                    "type": "Lecture",
                    "instructor": "",
                }
            ],
        }
    return {
        "semester": f"Fall {year - 1}-{year}",
        "time": timezone.localtime(now, ZoneInfo("Asia/Beirut")).strftime("%b %d %Y, %H:%M:%S"),
        "courses": courses,
    }


def import_requests(term, rows, now):
    sections = {section.crn: section for section in term.sections.select_related("course")}
    courses = {section.course.code: section.course for section in sections.values()}
    people = {}
    seen = set()
    for index, row in enumerate(rows, 2):
        sid, major, year, code, crn, petition = row.values()
        section = sections.get(crn)
        if (
            not re.fullmatch(r"299990[0-9]{3}", sid)
            or not re.fullmatch(r"[A-Z][A-Z0-9]{0,9}", major)
            or year not in CLASSES
            or code not in courses
            or petition not in ("yes", "no")
            or (crn and (not section or section.course.code != code))
            or (sid, code) in seen
        ):
            raise ValidationError(
                f"Requests, row {index}. Check the demo ID, course, section, class and petition."
            )
        seen.add((sid, code))
        if sid not in people:
            people[sid] = Student.objects.create(
                pseudonym=f"XL-{term.code}-{sid[-3:]}",
                major=major,
                class_code=year,
                class_level=CLASSES[year],
            )
        student = people[sid]
        if (student.major, student.class_code) != (major, year):
            raise ValidationError(f"Requests, row {index}. Student details must agree across rows.")
        request = Request.objects.create(
            term=term,
            student=student,
            course=courses[code],
            requested_section=section,
            error_type=Request.ErrorType.CAPACITY,
            has_petition=petition == "yes",
            submitted_at=now,
        )
        StudentSubmission.objects.create(
            request=request,
            answers=[
                {"id": "student_id", "value": sid, "label": "Demo student ID", "display": sid}
            ],
        )
    return people


@transaction.atomic
def import_test(raw, actor):
    sheets = read_workbook(raw)
    now = timezone.now()
    for year in range(2099, 2049, -1):
        term, created = Term.objects.get_or_create(
            code=f"{year}10",
            defaults={"name": f"Excel test {2100 - year:02}", "term_type": Term.TermType.FALL},
        )
        if created:
            break
    else:
        raise ValidationError("The local Excel test semester slots are full.")
    Semester.objects.create(term=term, forms_open=False, closes_at=now)
    SemesterSetup.objects.create(
        term=term,
        intake_provider="internal",
        form_schema={"department_schedules": True, "excel_test": True},
    )
    setup_data.validate_rows("rooms", sheets["Rooms"], term)
    setup_data.apply_rows("rooms", sheets["Rooms"], term)
    resis.receive(term, catalog_payload(sheets["Catalog"], year, now))
    budgets = sheets["Allowances"]
    if {row["course"] for row in budgets} != set(
        term.sections.values_list("course__code", flat=True)
    ):
        raise ValidationError("Allowances must list every EECE course in Catalog exactly once.")
    setup_data.validate_rows("budgets", budgets, term)
    setup_data.apply_rows("budgets", budgets, term)
    people = import_requests(term, sheets["Requests"], now)
    registrations = io.StringIO()
    writer = csv.writer(registrations)
    writer.writerow(["TERM_CODE", "ID", "CRN", "MAJR_CODE1", "CLAS_CODE"])
    registered = set()
    for index, row in enumerate(sheets["Registrations"], 2):
        sid, crn = row["student_id"], row["crn"]
        if sid not in people:
            raise ValidationError(f"Registrations, row {index}. Use an ID from Requests.")
        registered.add(sid)
        writer.writerow([term.code, sid, crn, people[sid].major, people[sid].class_code])
    if registered != people.keys():
        raise ValidationError(
            "Include every requesting student in Registrations. "
            "A blank CRN marks an empty schedule."
        )
    report = department_schedules.preview(registrations.getvalue().encode(), "Excel test.csv", term)
    if report["issues"]:
        raise ValidationError(report["issues"][:5])
    department_schedules.apply(report, term, actor, now)
    failed = [str(detail) for passed, _, detail in setup_data.setup_checks(term) if not passed]
    if failed:
        raise ValidationError(failed)
    services.record(actor, term, "excel_test_workbook_imported", requests=len(sheets["Requests"]))
    return term


class TestWorkbookForm(forms.Form):
    workbook = forms.FileField(
        label="Excel test workbook",
        widget=forms.ClearableFileInput(attrs={"accept": ".xlsx", "class": "form-control"}),
    )


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request):
    if not settings.DEBUG or not request.user.has_perm("core.generate_suggestions"):
        raise Http404
    form = TestWorkbookForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        file = form.cleaned_data["workbook"]
        try:
            term = import_test(file.read(2_000_001), request.user)
        except (ValidationError, resis.ResisError) as exc:
            form.add_error("workbook", exc)
        else:
            return redirect(url("dashboard", term))
    return render(request, "workflow/excel_test.html", {"form": form})

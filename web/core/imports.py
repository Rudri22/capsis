"""Bounded template imports. Preview and confirmation use the same validation rules."""

import csv
import io
import re
from datetime import datetime, time
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .models import Course, Request, Section, Student, Term

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 1000
HEADERS = {
    "sections": [
        "term",
        "course",
        "crn",
        "section",
        "days",
        "start_time",
        "end_time",
        "capacity",
        "room_capacity",
        "instructor",
    ],
    "requests": [
        "pseudonym",
        "major",
        "class",
        "course",
        "requested_crn",
        "error_type",
        "petition",
        "submitted_at",
    ],
}
# The one class-standing mapping (student form, uploads and registration files). AUB codes
# follow the engineering years: Sophomore (SO) is the first year, E1, and Fourth-Year Senior
# (S4) the fourth, E4. The past request forms used E1-E4 for the same years.
CLASSES = {
    "E1": ("E1", 1),
    "FR": ("E1", 1),
    "SO": ("E1", 1),
    "E2": ("E2", 2),
    "JR": ("E2", 2),
    "E3": ("E3", 3),
    "SR": ("E3", 3),
    "E4": ("E4", 4),
    "S4": ("E4", 4),
    "GR": ("GR", 5),
    "PG": ("GR", 5),
    "GRADUATE": ("GR", 5),
    "PHD": ("PhD", 6),
    "PH": ("PhD", 6),
}


def text(value):
    if value is None:
        return ""
    return " ".join(str(value).split())


def read_file(upload, kind):
    """Return JSON-safe source cells; never retain the original file."""
    if upload.size > MAX_BYTES:
        raise ValidationError("File must be 2 MB or smaller.")
    raw = upload.read(MAX_BYTES + 1)
    name = upload.name.lower()
    try:
        if name.endswith(".csv"):
            rows = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
            values = []
            for row in rows:
                values.append(row)
                if len(values) > MAX_ROWS + 1:
                    raise ValidationError("Use at most 1,000 data rows per file.")
        elif name.endswith(".xlsx"):
            with ZipFile(io.BytesIO(raw)) as archive:
                if sum(item.file_size for item in archive.infolist()) > 20 * MAX_BYTES:
                    raise ValidationError("Expanded workbook is too large.")
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
            try:
                if len(book.sheetnames) != 1:
                    raise ValidationError("Use one worksheet per upload.")
                sheet = book.active
                sheet.reset_dimensions()
                values = []
                for row in sheet.iter_rows():
                    if len(row) > 30:
                        raise ValidationError("Too many columns; use a downloaded template.")
                    # Formula text remains visible and fails row validation, rather than executing.
                    values.append(
                        [
                            cell.value.isoformat()
                            if isinstance(cell.value, (datetime, time))
                            else text(cell.value)
                            for cell in row
                        ]
                    )
                    if len(values) > MAX_ROWS + 1:
                        raise ValidationError("Use at most 1,000 data rows per file.")
            finally:
                book.close()
        else:
            raise ValidationError("Use a UTF-8 CSV or .xlsx file.")
    except (
        UnicodeError,
        csv.Error,
        BadZipFile,
        OSError,
        ValueError,
        KeyError,
        ParseError,
        InvalidFileException,
    ) as exc:
        raise ValidationError(
            "Cannot read this file; use a downloaded CSV or XLSX template."
        ) from exc
    if not values:
        raise ValidationError("The file is empty.")
    headers = [text(cell).lower().replace(" ", "_") for cell in values[0]]
    if len(headers) != len(set(headers)) or set(headers) != set(HEADERS[kind]):
        raise ValidationError("Columns must match the template: " + ", ".join(HEADERS[kind]))
    records = []
    for number, cells in enumerate(values[1:], start=2):
        if not any(text(cell) for cell in cells):
            continue
        records.append({"number": number, "cells": [text(cell) for cell in cells]})
    if not records:
        raise ValidationError("Add at least one data row below the header.")
    return {"headers": headers, "records": records}


def course_code(value):
    # A slash may omit the repeated subject: EECE 412/612.
    codes = []
    subject = ""
    for part in value.upper().split("/"):
        match = re.fullmatch(r"\s*([A-Z]{2,8})?[\s-]*(\d{3})([A-Z]?)\s*", part)
        if not match or not (match[1] or subject):
            raise ValueError("Use a course such as EECE 430 or EECE 503N.")
        subject = match[1] or subject
        codes.append(f"{subject} {match[2]}{match[3]}")
    aliases = " / ".join(codes[1:])
    if len(aliases) > 40:
        raise ValueError("Cross-listed course aliases exceed 40 characters.")
    return codes[0], aliases


def minutes(value):
    if value.upper() in ("", "TBA"):
        return None
    cleaned = value.upper().replace(" ", "")
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M%p", "%I%p"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            if parsed.second:
                raise ValueError("Use whole minutes.")
            return parsed.hour * 60 + parsed.minute
        except ValueError:
            continue
    if re.fullmatch(r"\d{3,4}", cleaned):
        hour, minute = divmod(int(cleaned), 100)
        if hour < 24 and minute < 60:
            return hour * 60 + minute
    raise ValueError("Use HH:MM, 9:30 AM, 930, or TBA.")


def integer(value, maximum=32767, optional=False):
    if optional and value.upper() in ("", "TBA"):
        return None
    # Excel may serialize integral cells as 21301.0.
    value = re.sub(r"\.0$", "", value)
    if not re.fullmatch(r"\d+", value) or int(value) > maximum:
        raise ValueError(f"Use a whole number from 0 to {maximum}.")
    return int(value)


def identifier(value, maximum):
    value = re.sub(r"\.0$", "", value)
    if not re.fullmatch(r"[0-9A-Za-z-]+", value) or len(value) > maximum:
        raise ValueError(f"Required; use at most {maximum} letters, digits or hyphens.")
    return value


def validate(source, kind, term, *, corrections=False):
    """Collect field errors for every row without writing domain data."""
    result = []
    seen = {}
    profiles = {}
    for record in source["records"]:
        cells = record["cells"]
        row = {
            "number": record["number"],
            "values": [],
            "errors": [],
            "warnings": [],
            "data": {},
            "include": True,
        }
        result.append(row)
        if len(cells) != len(source["headers"]):
            row["errors"].append("Column count does not match the header.")
        raw = dict(zip(source["headers"], cells, strict=False))
        data = row["data"]

        def field(name, convert=lambda v: v, raw=raw, row=row):
            try:
                value = raw.get(name, "")
                if value.startswith(("=", "+", "@")):
                    raise ValueError("Formulas are not accepted.")
                return convert(value)
            except (ValueError, TypeError) as exc:
                row["errors"].append(f"{name}: {exc}")
                return None

        code = field("course", course_code)
        if code:
            data["course"], data["aliases"] = code
        if kind == "sections":
            if field("term") != term.code:
                row["errors"].append("term: Must match the selected term.")
            data["crn"] = field("crn", lambda v: identifier(v, 10))
            data["number"] = field("section", lambda v: identifier(v, 5))
            days = field("days", lambda v: re.sub(r"[\s,/-]", "", v.upper()))
            if days in ("TBA", ""):
                days = ""
            if days and any(day not in "MTWRFSU" for day in days):
                row["errors"].append("days: Use MTWRFSU; R means Thursday.")
            data["days"] = "".join(day for day in "MTWRFSU" if day in (days or ""))
            data["start_minute"] = field("start_time", minutes)
            data["end_minute"] = field("end_time", minutes)
            start, end = data["start_minute"], data["end_minute"]
            if (start is None) != (end is None) or (start is not None and end <= start):
                row["errors"].append("times: Provide both times with end after start, or both TBA.")
            if start is not None and not data["days"]:
                row["errors"].append("days: Required for a scheduled meeting.")
            for name in ("capacity", "room_capacity"):
                data[name] = field(name, lambda v: integer(v, optional=True))
            cap, room = data["capacity"], data["room_capacity"]
            if cap is not None and room is not None and cap > room:
                row["errors"].append("capacity: Cannot exceed room capacity.")
            data["instructor"] = field("instructor") or ""
            if len(data["instructor"]) > 120:
                row["errors"].append("instructor: At most 120 characters.")
            key = data["crn"]
            existing = Section.objects.filter(term=term, crn=key).select_related("course").first()
            if corrections:
                if not existing:
                    row["errors"].append("crn: Not found in this term; use the new-section import.")
                elif (
                    existing.course.code != data.get("course") or existing.number != data["number"]
                ):
                    row["errors"].append("crn: Course and section must match the existing section.")
            if not corrections and existing:
                row["errors"].append(
                    "crn: Already exists in this term; existing rows are preserved."
                )
        else:
            pseudonym = field("pseudonym")
            if not pseudonym or not re.fullmatch(r"S-[A-Za-z0-9-]{4,18}", pseudonym):
                row["errors"].append("pseudonym: Use a prepared S- pseudonym, never an ID or name.")
            data["pseudonym"] = pseudonym
            major = field("major", str.upper)
            if not major or not re.fullmatch(r"[A-Z0-9_-]{1,10}", major):
                row["errors"].append("major: Required; use up to 10 code characters.")
            data["major"] = major
            klass = field("class", lambda v: CLASSES[v.upper()] if v.upper() in CLASSES else None)
            if klass is None:
                row["errors"].append("class: Use E1-E4, SO, JR, SR, S4, GR, PhD, FR or PG.")
            else:
                data["class_code"], data["class_level"] = klass
            crn = field("requested_crn", lambda v: identifier(v, 10) if v else "")
            data["requested_section_id"] = None
            if code:
                options = Section.objects.filter(term=term, course__code=code[0])
                if not options.exists():
                    row["errors"].append("course: Upload sections for this course and term first.")
                if crn:
                    section = options.filter(crn=crn).first()
                    if section:
                        data["requested_section_id"] = section.pk
                    else:
                        row["errors"].append("requested_crn: Must belong to this course and term.")
            data["error_type"] = field("error_type", str.lower)
            if data["error_type"] not in Request.ErrorType.values:
                row["errors"].append("error_type: Use capacity, class, prereq or major.")
            petition = field("petition", str.lower)
            if petition not in ("yes", "no", "true", "false", "1", "0"):
                row["errors"].append("petition: Use yes/no, true/false or 1/0.")
            data["has_petition"] = petition in ("yes", "true", "1")

            def timestamp(value):
                parsed = parse_datetime(value)
                if parsed is None:
                    raise ValueError("Use an ISO date and time, e.g. 2026-10-22T09:00:00+03:00.")
                if timezone.is_naive(parsed):
                    parsed = timezone.make_aware(parsed)
                return parsed.isoformat()

            data["submitted_at"] = field("submitted_at", timestamp)
            profile = (major, klass)
            if pseudonym in profiles and profiles[pseudonym] != profile:
                row["errors"].append("pseudonym: Conflicting major/class in this file.")
            profiles[pseudonym] = profile
            existing = Student.objects.filter(pseudonym=pseudonym).first()
            if (
                existing
                and (existing.major, (existing.class_code, existing.class_level)) != profile
            ):
                row["errors"].append("pseudonym: Major/class differs from the saved student.")
            key = (pseudonym, code[0] if code else None)
            if (
                code
                and Request.objects.filter(
                    term=term, student__pseudonym=pseudonym, course__code=code[0]
                ).exists()
            ):
                row["errors"].append(
                    "request: Already exists; decisions and suggestions are preserved."
                )
        if key in seen:
            previous = seen[key]
            if kind == "requests" and not row["errors"] and not previous["errors"]:
                latest = max(
                    (previous, row), key=lambda r: datetime.fromisoformat(r["data"]["submitted_at"])
                )
                older = row if latest is previous else previous
                older["include"] = False
                older["warnings"].append(
                    f"Repeat submission; row {latest['number']} is the latest."
                )
                seen[key] = latest
            else:
                row["errors"].append(f"Duplicate of row {previous['number']}.")
        else:
            seen[key] = row
        labels = {
            "course": "Course",
            "aliases": "Cross-listed as",
            "crn": "CRN",
            "number": "Section",
            "days": "Days",
            "start_minute": "Start time",
            "end_minute": "End time",
            "capacity": "Registration limit",
            "room_capacity": "Room capacity",
            "instructor": "Instructor",
            "pseudonym": "Pseudonym",
            "major": "Major",
            "class_code": "Class",
            "error_type": "Error type",
            "has_petition": "Petition",
            "submitted_at": "Submitted at",
        }
        for name, value in data.items():
            if name not in labels or (name == "aliases" and not value):
                continue
            if name in ("start_minute", "end_minute") and value is not None:
                value = f"{value // 60:02d}:{value % 60:02d}"
            if name == "has_petition":
                value = "Yes" if value else "No"
            row["values"].append(f"{labels[name]}: {value if value is not None else 'TBA'}")
        if kind == "requests":
            row["values"].append(f"Requested CRN: {crn or 'Any section'}")
        row["original"] = [f"{name}: {value}" for name, value in raw.items()]
    return result


@transaction.atomic
def save_import(source, kind, term):
    """Revalidate current database state and commit the whole file or nothing."""
    term = Term.objects.select_for_update().get(pk=term.pk)
    rows = validate(source, kind, term)
    if any(row["errors"] for row in rows):
        return rows, 0
    count = 0
    for row in rows:
        if not row["include"]:
            continue
        data = row["data"].copy()
        code, aliases = data.pop("course"), data.pop("aliases")
        course, _ = Course.objects.get_or_create(
            code=code,
            defaults={
                "level": int(re.search(r"\d", code)[0]) * 100,
                "is_grad": int(re.search(r"\d", code)[0]) >= 6,
                "cross_listed_as": aliases,
            },
        )
        if kind == "sections":
            Section.objects.create(term=term, course=course, **data)
        else:
            student, _ = Student.objects.get_or_create(
                pseudonym=data.pop("pseudonym"),
                defaults={name: data[name] for name in ("major", "class_code", "class_level")},
            )
            # Lock shared profiles before checking again, including concurrent term uploads.
            student = Student.objects.select_for_update().get(pk=student.pk)
            if (student.major, student.class_code, student.class_level) != tuple(
                data[name] for name in ("major", "class_code", "class_level")
            ):
                raise ValidationError("Student data changed; upload the file again.")
            for name in ("major", "class_code", "class_level"):
                data.pop(name)
            data["submitted_at"] = datetime.fromisoformat(data["submitted_at"])
            Request.objects.create(term=term, student=student, course=course, **data)
        count += 1
    return rows, count

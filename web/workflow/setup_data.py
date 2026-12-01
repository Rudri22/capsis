"""Validated, previewable semester files and conservative shared-room resources."""

import csv
import hashlib
import io
import json
import re
from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils.crypto import salted_hmac

from core.imports import CLASSES
from core.models import Course, Section, Student

from .models import CourseSeatBudget, Meeting, SeatHeadroom, StudentAccess
from .setup_models import SemesterRoom, SemesterStudent

HEADERS = {
    "rooms": ["room", "capacity", "status"],
    "sections": [
        "course",
        "crn",
        "section",
        "public_limit",
        "enrolled",
        "room",
        "days",
        "start_time",
        "end_time",
        "instructor",
    ],
    "meetings": ["crn", "kind", "room", "days", "start_time", "end_time"],
    "budgets": ["course", "extra_seats"],
    "students": ["username", "major", "class"],
    "schedules": ["username", "crn"],
}
GUIDANCE = {
    "rooms": "One row per room. capacity is its physical limit; status is confirmed or uncertain.",
    "sections": (
        "One row per CRN. public_limit is the registration limit; enrolled is the "
        "current total, not the requested extra seats. Import rooms first. Times: "
        "HH:MM; days: MTWRFSU (R = Thursday)."
    ),
    "meetings": (
        "Optional: all lecture, lab and tutorial meetings for each included CRN. "
        "Replaces the full meeting list for those CRNs. Sections without this file "
        "use their main timetable."
    ),
    "budgets": (
        "extra_seats is the department's total additional-seat allowance per "
        "course, across all its sections."
    ),
    "students": (
        "Existing verified account username, major and class (E1-E4, GR or PhD). "
        "This links access; it does not create accounts or passwords. Existing "
        "verified pseudonyms are preserved."
    ),
    "schedules": (
        "Current registrations only. Each listed student's complete timetable "
        "replaces their registrations for this semester. Leave crn blank only to "
        "confirm no current registrations. Link students first; other semesters are "
        "preserved."
    ),
}


def fingerprint(term):
    payload = {
        "rooms": list(term.setup_rooms.values()),
        "sections": list(term.sections.values()),
        "headroom": list(SeatHeadroom.objects.filter(section__term=term).values()),
        "meetings": list(Meeting.objects.filter(section__term=term).values()),
        "budgets": list(CourseSeatBudget.objects.filter(term=term).values()),
        "students": list(term.student_roster.values()),
        "access": list(StudentAccess.objects.values()),
        "accounts": list(
            get_user_model().objects.values(
                "pk", "username", "is_active", "is_staff", "is_superuser"
            )
        ),
        "registrations": list(
            Student.current_sections.through.objects.filter(section__term=term).values()
        ),
    }
    return hashlib.sha256(json.dumps(payload, default=str, sort_keys=True).encode()).hexdigest()


def integer(value, label):
    if not value.isdecimal() or not 0 <= int(value) <= 32000:
        raise ValueError(f"{label}: enter a whole number from 0 to 32000.")
    return int(value)


def slot(row):
    if (
        not row["days"]
        or len(set(row["days"])) != len(row["days"])
        or set(row["days"]) - set("MTWRFSU")
    ):
        raise ValueError("Days must use M, T, W, R, F, S, U without repeats.")

    def minute(value):
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Times must use 24-hour HH:MM.")
        h, m = value.split(":")
        return int(h) * 60 + int(m)

    start, end = minute(row["start_time"]), minute(row["end_time"])
    if start >= end:
        raise ValueError("The end must be after the start.")
    return start, end


def parse_file(kind, raw, term):
    if kind not in HEADERS or len(raw) > 2 * 1024 * 1024:
        raise ValidationError("Choose a supported CSV file smaller than 2 MB.")
    if kind == "rooms" and raw.startswith(b"PK"):
        from .room_defaults import import_rows

        rows = import_rows(raw, term)
        if not rows:
            raise ValidationError("The file has no room rows.")
        validate_rows(kind, rows, term)
        return rows
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        headers = HEADERS[kind]
        legacy_budget = kind == "budgets" and reader.fieldnames == [*headers, "budget_group"]
        if reader.fieldnames != headers and not legacy_budget:
            raise ValidationError(
                "Use the downloaded template, keeping its column names and order."
            )
        rows = []
        for row in reader:
            if len(rows) >= 10000:
                raise ValidationError("Upload no more than 10,000 rows at a time.")
            if None in row or any(v is None for v in row.values()):
                raise ValidationError(
                    "Each row must have the same number of columns as the template."
                )
            row = {k: v.strip() for k, v in row.items()}
            if any(len(v) > 200 or v.startswith(("=", "+", "@")) for v in row.values()):
                raise ValidationError(
                    "Use plain text values of at most 200 characters, without spreadsheet formulas."
                )
            rows.append(row)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ValidationError("Use a UTF-8 CSV file.") from exc
    if not rows:
        raise ValidationError("The file has no data rows.")
    validate_rows(kind, rows, term)
    return rows


def validate_rows(kind, rows, term):
    seen = set()
    groups = {}
    for line, row in enumerate(rows, 2):
        try:
            key = (
                tuple(row.values())
                if kind == "meetings"
                else tuple(
                    row[k]
                    for k in {
                        "rooms": ["room"],
                        "sections": ["crn"],
                        "budgets": ["course"],
                        "students": ["username"],
                        "schedules": ["username", "crn"],
                    }.get(kind, [])
                )
            )
            if key in seen:
                raise ValueError("Duplicate record in this file.")
            seen.add(key)
            if kind == "rooms":
                if not row["room"] or len(row["room"]) > 40:
                    raise ValueError("Room is required (up to 40 characters).")
                integer(row["capacity"], "Capacity")
                if row["status"] not in ("confirmed", "uncertain"):
                    raise ValueError("Status must be confirmed or uncertain.")
            if kind in ("sections", "meetings"):
                room = term.setup_rooms.filter(room=row["room"]).first()
                if room is None:
                    raise ValueError(
                        "Room is missing from this semester's room list. Import rooms first."
                    )
                slot(row)
                if kind == "sections":
                    if not re.fullmatch(r"[A-Z]{2,10} \d{3}[A-Z]?", row["course"]):
                        raise ValueError("Use a canonical course code such as EECE 310.")
                    if (
                        not re.fullmatch(r"\d{1,10}", row["crn"])
                        or not 1 <= len(row["section"]) <= 5
                        or len(row["instructor"]) > 120
                    ):
                        raise ValueError("Check the CRN, section number and instructor length.")
                    public = integer(row["public_limit"], "Public limit")
                    enrolled = integer(row["enrolled"], "Enrolled")
                    if max(public, enrolled) > room.capacity:
                        raise ValueError(
                            "The public limit and enrollment must not exceed the room limit."
                        )
                    existing = term.sections.filter(crn=row["crn"]).first()
                    if existing and existing.course.code != row["course"]:
                        raise ValueError("An existing CRN cannot be reassigned to another course.")
                    if existing and existing.enrolled_students.count() > enrolled:
                        raise ValueError(
                            "Reported enrollment cannot be lower than linked registrations. "
                            "Correct the student schedule file first."
                        )
                else:
                    section = term.sections.filter(crn=row["crn"]).first()
                    if not section:
                        raise ValueError("Import this CRN in the section file first.")
                    if not row["kind"] or len(row["kind"]) > 20:
                        raise ValueError("Meeting kind is required (up to 20 characters).")
            if kind == "budgets":
                if not Course.objects.filter(code=row["course"]).exists():
                    raise ValueError("Course does not exist. Import its sections first.")
                seats = integer(row["extra_seats"], "Extra seats")
                group = row.get("budget_group", "")
                if len(group) > 100:
                    raise ValueError("Budget group must be at most 100 characters.")
                if group and group in groups and groups[group] != seats:
                    raise ValueError(
                        "Courses in one budget group must use the same total allowance."
                    )
                if group:
                    groups[group] = seats
            if kind in ("students", "schedules"):
                user = (
                    get_user_model()
                    .objects.filter(username=row["username"], is_active=True)
                    .first()
                )
                if (
                    not user
                    or user.is_staff
                    or user.is_superuser
                    or user.groups.filter(permissions__codename="view_request").exists()
                    or user.user_permissions.filter(codename="view_request").exists()
                ):
                    raise ValueError(
                        "Use an existing active student account, without staff access."
                    )
                if kind == "students":
                    if (
                        not row["major"]
                        or len(row["major"]) > 10
                        or row["class"].upper() not in CLASSES
                    ):
                        raise ValueError(
                            "Provide major (up to 10 characters) and class E1-E4, GR or PhD."
                        )
                elif not term.student_roster.filter(access__user=user).exists() or (
                    row["crn"] and not term.sections.filter(crn=row["crn"]).exists()
                ):
                    raise ValueError("The student and CRN must both belong to this semester.")
        except ValueError as exc:
            raise ValidationError(f"Row {line}: {exc}") from exc
    if kind == "schedules":
        for username in {r["username"] for r in rows}:
            crns = [r["crn"] for r in rows if r["username"] == username]
            if "" in crns and len(crns) > 1:
                raise ValidationError(
                    "A no-registration row cannot be combined with CRNs for the same student."
                )
        for crn in {r["crn"] for r in rows if r["crn"]}:
            section = term.sections.get(crn=crn)
            replaced = {r["username"] for r in rows}
            retained = section.enrolled_students.exclude(
                studentaccess__user__username__in=replaced
            ).count()
            if (
                not hasattr(section, "headroom")
                or retained + sum(r["crn"] == crn for r in rows) > section.headroom.enrolled
            ):
                raise ValidationError(
                    f"CRN {crn}: linked registrations exceed the section's reported "
                    f"enrollment. Correct the section total first."
                )
    if kind == "budgets":
        merged = {
            b.course.code: (b.seats, b.pool_key)
            for b in CourseSeatBudget.objects.filter(term=term).select_related("course")
        }
        for row in rows:
            course = row["course"]
            group = row.get("budget_group", merged.get(course, (0, ""))[1])
            merged[course] = int(row["extra_seats"]), group
        totals = {}
        for seats, group in merged.values():
            if group and group in totals and totals[group] != seats:
                raise ValidationError(
                    "An existing course shares this budget group with a different "
                    "allowance. Include every course in that group in the "
                    "correction."
                )
            totals[group] = seats


def apply_rows(kind, rows, term):
    """Caller holds the term lock and has validated the entire file."""
    if kind == "rooms":
        for r in rows:
            SemesterRoom.objects.update_or_create(
                term=term,
                room=r["room"],
                defaults={"capacity": int(r["capacity"]), "status": r["status"]},
            )
    elif kind == "sections":
        for r in rows:
            course, _ = Course.objects.get_or_create(
                code=r["course"],
                defaults={
                    "level": int(re.search(r"\d", r["course"])[0]) * 100,
                    "is_grad": int(re.search(r"\d", r["course"])[0]) >= 6,
                },
            )
            room = term.setup_rooms.get(room=r["room"])
            start, end = slot(r)
            section, _ = Section.objects.update_or_create(
                term=term,
                crn=r["crn"],
                defaults={
                    "course": course,
                    "number": r["section"],
                    "capacity": int(r["public_limit"]),
                    "room_capacity": room.capacity,
                    "room": room.room,
                    "days": r["days"],
                    "start_minute": start,
                    "end_minute": end,
                    "instructor": r["instructor"],
                },
            )
            SeatHeadroom.objects.update_or_create(
                section=section,
                defaults={
                    "term_name": term.name,
                    "crn": section.crn,
                    "course_label": course.code,
                    "request_count": 0,
                    "enrolled": int(r["enrolled"]),
                    "public_capacity": section.capacity,
                    "room": room.room,
                    "room_capacity": room.capacity,
                    "seats_left": 0,
                    "source_digest": "",
                    "captured_on": date.today(),
                    "resources": [],
                },
            )
    elif kind == "meetings":
        Meeting.objects.filter(
            section__term=term, section__crn__in={r["crn"] for r in rows}
        ).delete()
        for r in rows:
            start, end = slot(r)
            Meeting.objects.create(
                section=term.sections.get(crn=r["crn"]),
                kind=r["kind"],
                room=r["room"],
                days=r["days"],
                start_minute=start,
                end_minute=end,
            )
    elif kind == "budgets":
        for r in rows:
            defaults = {"seats": int(r["extra_seats"]), "from_history": False}
            if "budget_group" in r:
                defaults["pool_key"] = r["budget_group"]
            CourseSeatBudget.objects.update_or_create(
                term=term,
                course=Course.objects.get(code=r["course"]),
                defaults=defaults,
            )
    elif kind == "students":
        for r in rows:
            user = get_user_model().objects.get(username=r["username"])
            klass, level = CLASSES[r["class"].upper()]
            access = StudentAccess.objects.filter(user=user).first()
            if not access:
                pseudonym = (
                    "S-" + salted_hmac("capsis.student.account", str(user.pk)).hexdigest()[:16]
                )
                student = Student.objects.create(
                    pseudonym=pseudonym, major=r["major"], class_code=klass, class_level=level
                )
                access = StudentAccess.objects.create(user=user, student=student)
            SemesterStudent.objects.update_or_create(
                term=term,
                access=access,
                defaults={"major": r["major"], "class_code": klass, "class_level": level},
            )
    elif kind == "schedules":
        for username in {r["username"] for r in rows}:
            student = term.student_roster.get(access__user__username=username).access.student
            student.current_sections.remove(*student.current_sections.filter(term=term))
            student.current_sections.add(
                *term.sections.filter(crn__in=[r["crn"] for r in rows if r["username"] == username])
            )
            term.student_roster.filter(access__user__username=username).update(
                schedule_confirmed=True
            )
    if kind in ("rooms", "sections", "meetings"):
        refresh_resources(term)


def refresh_resources(term):
    """Every overlapping room/time segment is one shared seat constraint.

    Protect public vacancies as well as existing enrollment. A student placed in
    a section consumes one seat in every meeting resource used by that section.
    """
    rooms = {r.room: r for r in term.setup_rooms.all()}
    sections = list(term.sections.select_related("headroom").prefetch_related("meetings"))
    latest = term.resis_snapshots.first()
    if latest and latest.applied:
        offered = {row["crn"] for row in latest.courses}
        for section in sections:
            if section.crn not in offered and hasattr(section, "headroom"):
                source = section.headroom
                source.resources = []
                source.seats_left = None
                source.note = "Absent from the latest RESIS snapshot; unavailable for allocation."
                source.save(update_fields=["resources", "seats_left", "note"])
        sections = [section for section in sections if section.crn in offered]
    groups = {}
    for s in sections:
        meetings = list(s.meetings.all()) or [s]
        for m in meetings:
            for day in m.days:
                groups.setdefault((m.room, day), []).append((s, m.start_minute, m.end_minute))
    resources = {s.pk: [] for s in sections}
    for (name, day), slots in groups.items():
        room = rooms.get(name)
        bounds = sorted({v for _, a, b in slots for v in (a, b) if v is not None})
        for start, end in zip(bounds, bounds[1:], strict=False):
            active = {
                s.pk: s
                for s, a, b in slots
                if a is not None and b is not None and a < end and b > start
            }
            if not active:
                continue
            known = (
                room
                and room.status == "confirmed"
                and all(hasattr(s, "headroom") for s in active.values())
            )
            occupied = sum(
                max(s.capacity or 0, s.headroom.enrolled or 0)
                for s in active.values()
                if hasattr(s, "headroom")
            )
            left = max(0, room.capacity - occupied) if known else 0
            resource = {
                "key": f"setup:{name}:{day}:{start}:{end}",
                "room": name,
                "left": left,
                "status": "confirmed" if known else "uncertain",
            }
            for pk in active:
                resources[pk].append(resource)
    for s in sections:
        if not hasattr(s, "headroom"):
            continue
        source = s.headroom
        room = rooms.get(s.room)
        source.room_capacity = room.capacity if room else None
        source.public_capacity = s.capacity
        source.resources = resources[s.pk]
        source.seats_left = min((r["left"] for r in source.resources), default=0)
        source.note = (
            "Shared room limits protect existing enrollment and public registration places."
        )
        source.source_digest = hashlib.sha256(
            json.dumps(source.resources, sort_keys=True).encode()
        ).hexdigest()
        source.save()
        s.room_capacity = source.room_capacity
        s.save(update_fields=["room_capacity"])


def section_ready(s, rooms=None):
    if rooms is None:
        rooms = {r.room: r for r in s.term.setup_rooms.all()}
    meetings = list(s.meetings.all()) or [s]
    return (
        hasattr(s, "headroom")
        and s.capacity is not None
        and s.headroom.enrolled is not None
        and not any(
            m.room not in rooms
            or rooms[m.room].status != "confirmed"
            or not m.days
            or set(m.days) - set("MTWRFSU")
            or m.start_minute is None
            or m.end_minute is None
            or not 0 <= m.start_minute < m.end_minute <= 1440
            for m in meetings
        )
        and all(max(s.capacity, s.headroom.enrolled) <= rooms[m.room].capacity for m in meetings)
    )


def setup_checks(term):
    sections = list(term.sections.select_related("headroom").prefetch_related("meetings"))
    budgets = set(CourseSeatBudget.objects.filter(term=term).values_list("course_id", flat=True))
    rooms = {r.room: r for r in term.setup_rooms.all()}
    issues = [s for s in sections if not section_ready(s, rooms)]
    checks = [
        (
            bool(sections) and not issues,
            "Rooms and section timetable",
            f"{len(sections)} sections · {len(issues)} need review",
        ),
        (
            bool(sections) and all(s.course_id in budgets for s in sections),
            "Department seat budgets",
            "Set an additional-seat allowance for every course, including zero.",
        ),
        (
            term.student_roster.exists(),
            "Student access",
            f"{term.student_roster.count()} linked accounts",
        ),
        (
            term.student_roster.exists()
            and not term.student_roster.filter(schedule_confirmed=False).exists(),
            "Current student schedules",
            "Upload current registrations, or explicitly confirm no registrations "
            "with a blank CRN.",
        ),
    ]
    if hasattr(term, "setup") and term.setup.form_schema.get("department_schedules"):
        from .department_schedules import readiness

        ready, detail = readiness(term)
        checks[2] = (
            term.requests.exists(),
            "Student requests",
            f"{term.requests.count()} requests matched by student ID",
        )
        checks[3] = (ready, "Department student schedules", detail)
    return checks

"""Validate course-only observations; do not infer rooms, budgets or student schedules."""

import hashlib
import json
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from core.models import Course, Section, Term

from .history_models import HistoricalBatch
from .models import Meeting, SeatHeadroom
from .resis_models import ResisSnapshot


class ResisError(ValueError):
    pass


MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024
CLOCK = re.compile(r"(?:[01]?\d|2[0-3]):[0-5]\d")


def text(value, maximum):
    if not isinstance(value, str) or len(value) > maximum or "\x00" in value:
        raise ResisError("Invalid RESIS text field.")
    return value.strip()


def count(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,5}", value.strip()):
        value = int(value)
    return value if type(value) is int and 0 <= value <= 32767 else None


def clock_minutes(value, *, end=False):
    if end and value == "24:00":
        return 1440
    if not isinstance(value, str) or not CLOCK.fullmatch(value):
        return None
    hours, minutes = map(int, value.split(":"))
    return hours * 60 + minutes


def validate(term, payload):
    if not isinstance(payload, dict) or set(payload) != {"time", "semester", "courses"}:
        raise ResisError("Send only the RESIS semester timestamp, label and course catalog.")
    if not re.fullmatch(r"\d{4}(10|20|30)", term.code):
        raise ResisError("This semester needs a valid Banner term code before connecting RESIS.")
    seasons = {"10": "Fall", "20": "Spring", "30": "Summer"}
    expected = f"{seasons.get(term.code[4:], '')} {int(term.code[:4])-1}-{term.code[:4]}"
    if payload["semester"] != expected:
        raise ResisError("RESIS semester does not match the selected CAP-SIS semester.")
    try:
        updated = datetime.strptime(payload["time"], "%b %d %Y, %H:%M:%S").replace(
            tzinfo=ZoneInfo("Asia/Beirut")
        )
    except (ValueError, TypeError) as exc:
        raise ResisError("RESIS source timestamp is missing or invalid.") from exc
    if updated > timezone.now() + timedelta(minutes=10):
        raise ResisError("RESIS source timestamp is in the future.")
    raw = payload["courses"]
    if not isinstance(raw, dict) or not 1 <= len(raw) <= 20000:
        raise ResisError("An empty, invalid or oversized course response cannot be applied.")
    courses = []
    for crn, row in raw.items():
        if not isinstance(row, dict) or not re.fullmatch(r"\d{5}", crn):
            raise ResisError("Invalid RESIS CRN.")
        subject = text(row.get("subject"), 8)
        if row.get("crn") != crn or not re.fullmatch(r"[A-Z][A-Z0-9]{0,7}", subject):
            raise ResisError("Invalid RESIS subject or section identity.")
        num = text(row.get("num"), 12)
        section = text(row.get("section"), 5)
        if (
            not re.fullmatch(r"[A-Z0-9]{1,12}", num)
            or not section
            or (subject == "EECE" and not re.fullmatch(r"\d{3}[A-Z]*", num))
        ):
            raise ResisError("Invalid RESIS course or section number.")
        seats = row.get("seats", {})
        sessions = row.get("sessions")
        if not isinstance(seats, dict) or not isinstance(sessions, list) or len(sessions) > 30:
            raise ResisError("Invalid RESIS section data.")
        meetings = []
        has_time_without_days = False
        meetings_need_review = False
        for m in sessions:
            if not isinstance(m, dict):
                raise ResisError("Invalid meeting.")
            days = text(m.get("days"), 7)
            start, end = m.get("start"), m.get("end")
            if not days and start in ("TBA", "") and end in ("TBA", ""):
                continue
            a, b = clock_minutes(start), clock_minutes(end, end=True)
            if set(days) - set("MTWRFSU") or a is None or b is None or a >= b:
                # Retain the CRN and any verified meetings; staff must resolve this
                # section before using it in a timetable or proposing new seats.
                meetings_need_review = True
                continue
            if not days:
                # A clock range without weekdays is not a weekly meeting.
                has_time_without_days = True
                continue
            meetings.append(
                {
                    "days": days,
                    "start": a,
                    "end": b,
                    "room": text(m.get("location"), 200),
                    "kind": text(m.get("type"), 60),
                    "instructor": text(m.get("instructor"), 250),
                }
            )
        courses.append(
            {
                "crn": crn,
                "course": f"{subject} {num}",
                "number": section,
                "title": text(row.get("title"), 200),
                "instructor": text(row.get("mainProf"), 250),
                "capacity": count(seats.get("capacity")),
                "enrolled": count(seats.get("reserved")),
                "meetings": meetings,
                **({"has_time_without_days": True} if has_time_without_days else {}),
                **({"meetings_need_review": True} if meetings_need_review else {}),
            }
        )
    courses.sort(key=lambda r: r["crn"])
    digest = hashlib.sha256(
        json.dumps({"updated": updated.isoformat(), "courses": courses}, sort_keys=True).encode()
    ).hexdigest()
    return updated, courses, digest


@transaction.atomic
def receive(term, payload):
    term = Term.objects.select_for_update().get(pk=term.pk)
    if getattr(getattr(term, "setup", None), "form_schema", {}).get("test_recreate_pending"):
        raise ResisError(
            "Create this semester in CAP-SIS before syncing courses. Pairing is retained."
        )
    updated, courses, digest = validate(term, payload)
    existing = ResisSnapshot.objects.filter(term=term).first()
    if existing and updated < existing.source_updated_at:
        raise ResisError("An older RESIS snapshot cannot replace the latest data.")
    # An upgraded connector can expand a previously EECE-only observation at the
    # same source timestamp, provided every existing section is exactly unchanged.
    expanded = (
        existing
        and len(courses) > len(existing.courses)
        and all(r["course"].startswith("EECE ") for r in existing.courses)
        and all(r in courses for r in existing.courses)
    )
    if (
        existing
        and updated == existing.source_updated_at
        and digest != existing.digest
        and not expanded
    ):
        raise ResisError("Conflicting data has the same RESIS timestamp; review the source.")
    snapshot, created = ResisSnapshot.objects.get_or_create(
        term=term, digest=digest, defaults={"source_updated_at": updated, "courses": courses}
    )
    if not created:
        return snapshot
    if existing and existing.applied and existing.courses == courses:
        snapshot.applied = True
        snapshot.note = "RESIS checked. Course counts and meetings are unchanged."
        snapshot.save(update_fields=["applied", "note"])
        return snapshot
    if HistoricalBatch.objects.filter(term=term, active=True).exists() or term.plans.exists():
        snapshot.note = (
            "Snapshot saved for review. Existing history or solution protects the timetable."
        )
        snapshot.save(update_fields=["note"])
        return snapshot
    # Source counts and timetable may refresh before a solution is created. Department
    # budgets are never created or modified from enrollment totals. Missing room data
    # remains unknown, and allocatable shared-room headroom is not guessed.
    for row in courses:
        code = row["course"]
        # Other departments supply schedule choices only; do not create seats,
        # budgets, solver candidates or readiness requirements for them.
        if not code.startswith("EECE "):
            continue
        course, _ = Course.objects.get_or_create(
            code=code,
            defaults={
                "title": row["title"][:120],
                "level": int(code[5]) * 100,
                "is_lab": code.endswith("L"),
                "is_grad": int(code[5]) >= 6,
            },
        )
        section, _ = Section.objects.get_or_create(
            term=term, crn=row["crn"], defaults={"course": course, "number": row["number"]}
        )
        if section.course_id != course.pk:
            raise ResisError("A CRN changed course identity; review it before updating.")
        confirmed_meetings = [] if row.get("meetings_need_review") else row["meetings"]
        main = confirmed_meetings[0] if confirmed_meetings else None
        section.number, section.capacity = row["number"], row["capacity"]
        section.instructor = row["instructor"][:120]
        section.days = main["days"] if main else ""
        section.start_minute = main["start"] if main else None
        section.end_minute = main["end"] if main else None
        new_room = main["room"][-40:] if main else ""
        if section.room != new_room:
            section.room_capacity = None
        section.room = new_room
        section.save()
        Meeting.objects.filter(section=section).delete()
        Meeting.objects.bulk_create(
            [
                Meeting(
                    section=section,
                    kind=m["kind"][:20],
                    days=m["days"],
                    start_minute=m["start"],
                    end_minute=m["end"],
                    room=m["room"][-40:],
                )
                for m in confirmed_meetings
            ]
        )
        # Removing/recreating a semester preserves imported headroom as unlinked
        # source records (SET_NULL). Reattach the same term/CRN identity instead
        # of inserting a second record against its unique source key.
        prior = (
            SeatHeadroom.objects.select_for_update()
            .filter(term_name=term.name, crn=section.crn)
            .first()
        )
        if prior and prior.section_id not in (None, section.pk):
            raise ResisError(
                "Seat data is linked to another section. Review its semester identity."
            )
        lookup = {"pk": prior.pk} if prior else {"section": section}
        SeatHeadroom.objects.update_or_create(
            **lookup,
            defaults={
                "section": section,
                "term_name": term.name,
                "crn": section.crn,
                "course_label": f"{code}-{section.number}",
                "request_count": 0,
                "enrolled": row["enrolled"],
                "public_capacity": row["capacity"],
                "room": section.room,
                "room_capacity": section.room_capacity,
                "seats_left": None,
                "note": (
                    "RESIS counts updated. Physical/shared room headroom needs department review."
                ),
                "source_digest": digest,
                "captured_on": updated.date(),
                "resources": [],
            },
        )
    # Do not delete missing CRNs: retain their identity for requests, but stop allocation.
    for section in term.sections.exclude(crn__in=[r["crn"] for r in courses]):
        SeatHeadroom.objects.filter(section=section).update(
            seats_left=None,
            resources=[],
            source_digest=digest,
            note="Absent from the latest RESIS snapshot; review before allocating.",
        )
    snapshot.applied = True
    snapshot.note = "Timetable and enrollment counts updated. Review physical room headroom."
    if any(row.get("meetings_need_review") for row in courses):
        snapshot.note += " Some sections have meeting times that need review."
    if any(row["capacity"] is None or row["enrolled"] is None for row in courses):
        snapshot.note += " Some sections have unverified seat counts."
    snapshot.save(update_fields=["applied", "note"])
    if term.setup_rooms.exists():
        from .setup_data import refresh_resources

        refresh_resources(term)
    return snapshot

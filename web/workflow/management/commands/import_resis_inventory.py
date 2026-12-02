"""Validated full Resis inventory import; source files remain unchanged."""

import csv
import hashlib
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Course, Section, Term
from workflow.models import CourseSeatBudget, Meeting, SeatHeadroom, SectionRestriction


def number(value, optional=False):
    if value == "" and optional:
        return None
    if not re.fullmatch(r"-?\d+", value):
        raise CommandError(f"Invalid integer: {value!r}")
    return int(value)


def minute(value):
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise CommandError(f"Invalid time: {value!r}")
    h, m = map(int, value.split(":"))
    return h * 60 + m


def read_bundle(folder):
    tables, digest = {}, hashlib.sha256()
    for name in ("sections", "meetings", "rooms", "sharing_groups", "unmatched_request_crns"):
        path = folder / f"{name}.csv"
        raw = path.read_bytes()
        digest.update(name.encode() + raw)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            tables[name] = list(csv.DictReader(stream))
    sections, meetings, groups = {}, defaultdict(list), {}
    for row in tables["sections"]:
        key = row["term_code"], row["crn"]
        if key in sections or not re.fullmatch(r"\d{6}", key[0]):
            raise CommandError("Duplicate section or invalid term code.")
        if not re.fullmatch(r"EECE \d{3}[A-Z]*", row["course"]):
            raise CommandError("Unexpected course code.")
        for field in (
            "enrolled",
            "public_limit",
            "extra_seats_given_historical",
            "capacity_requests",
        ):
            if not 0 <= number(row[field]) <= 32767:
                raise CommandError(f"Invalid {field}.")
        if number(row["extra_seats_given_historical"]) != max(
            0, number(row["enrolled"]) - number(row["public_limit"])
        ):
            raise CommandError("Historical extra-seat arithmetic is inconsistent.")
        sections[key] = row
    for row in tables["sharing_groups"]:
        key = row["term_code"], row["sharing_group_id"]
        if key in groups or row["exact_same_time"] != "yes":
            raise CommandError("Duplicate or non-exact sharing group.")
        if number(row["room_capacity"]) - number(row["total_enrolled"]) != number(
            row["seats_left"]
        ):
            raise CommandError("Shared room arithmetic is inconsistent.")
        if any((key[0], crn) not in sections for crn in row["crns"].split()):
            raise CommandError("A sharing group references an unknown section.")
        groups[key] = row
    for row in tables["meetings"]:
        key = row["term_code"], row["crn"]
        if key not in sections:
            raise CommandError("Meeting references an unknown section.")
        if row["days"]:
            if set(row["days"]) - set("MTWRFSU") or minute(row["start_24"]) >= minute(
                row["end_24"]
            ):
                raise CommandError("Invalid meeting days or times.")
        elif row["start_24"] or row["end_24"]:
            raise CommandError("Meeting time lacks meeting days.")
        if row["room_capacity_status"] not in (
            "confirmed",
            "from schedule",
            "uncertain",
            "no room",
        ):
            raise CommandError("Unknown room verification status.")
        if row["room_capacity"]:
            if number(row["room_capacity"]) - number(row["group_enrolled"]) != number(
                row["seats_left_in_room"]
            ):
                raise CommandError("Meeting room arithmetic is inconsistent.")
        if row["sharing_group_id"]:
            group = groups.get((key[0], row["sharing_group_id"]))
            if not group or key[1] not in group["crns"].split():
                raise CommandError("Meeting sharing-group membership is inconsistent.")
            if (row["room"], row["room_capacity"], row["seats_left_in_room"]) != (
                group["room"],
                group["room_capacity"],
                group["seats_left"],
            ):
                raise CommandError("Meeting and sharing-group headroom disagree.")
        meetings[key].append(row)
    for key, row in sections.items():
        if not meetings[key] and "no room" not in row["flags"]:
            raise CommandError("Section has no meeting record (including TBA).")
        if any((key[0], crn) not in sections for crn in row["shared_with_crns"].split()):
            raise CommandError("Cross-listing references an unknown section.")
    return tables, sections, meetings, digest.hexdigest()


class Command(BaseCommand):
    help = "Preview or import all sections, exact meetings, sharing groups and room headroom."

    def add_arguments(self, parser):
        parser.add_argument("folder")
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            tables, source, schedules, digest = read_bundle(Path(options["folder"]))
        except (OSError, KeyError, ValueError) as exc:
            raise CommandError(f"Cannot read inventory: {exc}") from exc
        self.stdout.write(
            f"Validated {len(source)} sections, {len(tables['meetings'])} meetings, "
            f"{len(tables['sharing_groups'])} exact sharing groups."
        )
        if not options["apply"]:
            self.stdout.write("Preview only; nothing saved.")
            return
        terms, course_rows = {}, {}
        for row in source.values():
            terms[row["term_code"]], _ = Term.objects.get_or_create(
                code=row["term_code"],
                defaults={
                    "name": row["semester"],
                    "term_type": "fall" if row["semester"].startswith("Fall") else "spring",
                },
            )
            course_rows[row["course"]] = row
        list(
            Term.objects.filter(pk__in=[t.pk for t in terms.values()])
            .order_by("pk")
            .select_for_update()
        )
        courses = {}
        for code, row in course_rows.items():
            courses[code], _ = Course.objects.get_or_create(
                code=code,
                defaults={
                    "title": row["title"][:120],
                    "level": int(re.search(r"\d", code)[0]) * 100,
                    "is_lab": code.endswith("L"),
                    "is_grad": int(re.search(r"\d", code)[0]) >= 6,
                },
            )
        created = relabelled = 0
        for (term_code, crn), row in source.items():
            term = terms[term_code]
            section, new = Section.objects.get_or_create(
                term=term,
                crn=crn,
                defaults={"course": courses[row["course"]], "number": row["section"]},
            )
            created += new
            relabelled += not new and section.course_id != courses[row["course"]].pk
            section.course = courses[row["course"]]
            section.number, section.capacity = row["section"], number(row["public_limit"])
            section.room_capacity = number(row["tightest_room_capacity"], optional=True)
            section.room = row["tightest_room"]
            valid = [m for m in schedules[(term_code, crn)] if m["days"]]
            section.days = valid[0]["days"] if valid else ""
            section.start_minute = minute(valid[0]["start_24"]) if valid else None
            section.end_minute = minute(valid[0]["end_24"]) if valid else None
            section.save()
            Meeting.objects.filter(section=section).delete()
            Meeting.objects.bulk_create(
                [
                    Meeting(
                        section=section,
                        kind=m["meeting_type"][:20],
                        days=m["days"],
                        start_minute=minute(m["start_24"]),
                        end_minute=minute(m["end_24"]),
                        room=m["room"][:40],
                    )
                    for m in valid
                ]
            )
            resources = []
            for i, m in enumerate(schedules[(term_code, crn)]):
                if m["room_capacity_status"] == "no room":
                    continue
                resources.append(
                    {
                        "key": m["sharing_group_id"] or f"{term_code}:{crn}:{i}",
                        "left": number(m["seats_left_in_room"], optional=True),
                        "status": m["room_capacity_status"],
                        "room": m["room"],
                        "capacity": number(m["room_capacity"], optional=True),
                    }
                )
            SeatHeadroom.objects.update_or_create(
                term_name=term.name,
                crn=crn,
                defaults={
                    "section": section,
                    "course_label": f"{row['course']}-{row['section']}",
                    "request_count": number(row["capacity_requests"]),
                    "enrolled": number(row["enrolled"]),
                    "public_capacity": section.capacity,
                    "room": section.room,
                    "room_capacity": section.room_capacity,
                    "seats_left": number(row["seats_left_physical"], optional=True),
                    "note": row["flags"],
                    "source_digest": digest,
                    "captured_on": date(2026, 10, 30),
                    "resources": resources,
                },
            )
        absent = []
        for code, term in terms.items():
            for section in term.sections.exclude(crn__in=[crn for tc, crn in source if tc == code]):
                absent.append(section.crn)
                SectionRestriction.objects.update_or_create(
                    section=section,
                    defaults={
                        "no_additional_students": True,
                        "reason": "Absent from current Resis inventory.",
                    },
                )
                SeatHeadroom.objects.update_or_create(
                    term_name=term.name,
                    crn=section.crn,
                    defaults={
                        "section": section,
                        "course_label": f"{section.course.code}-{section.number}",
                        "request_count": 0,
                        "enrolled": None,
                        "public_capacity": None,
                        "room": "",
                        "room_capacity": None,
                        "seats_left": None,
                        "resources": [],
                        "note": (
                            "Absent from current Resis inventory; "
                            "retained for history, closed to allocations."
                        ),
                        "source_digest": digest,
                        "captured_on": date(2026, 10, 30),
                    },
                )
            # Connected course families share a budget; room groups remain separate.
            parent = {r["course"]: r["course"] for (tc, _), r in source.items() if tc == code}

            def find(c, parent=parent):
                while parent[c] != c:
                    c = parent[c]
                return c

            for (tc, _), row in source.items():
                if tc != code:
                    continue
                for other in row["shared_with_crns"].split():
                    a, b = find(row["course"]), find(source[(tc, other)]["course"])
                    parent[max(a, b)] = min(a, b)
            families = defaultdict(list)
            for course_code in parent:
                families[find(course_code)].append(course_code)
            for family in families.values():
                course_ids = [courses[c].pk for c in family]
                history = sum(
                    number(r["extra_seats_given_historical"])
                    for (tc, _), r in source.items()
                    if tc == code and r["course"] in family
                )
                manual = list(
                    CourseSeatBudget.objects.filter(
                        term=term, course_id__in=course_ids, from_history=False
                    )
                )
                seats = min((r.seats for r in manual), default=history)
                pool = "resis:" + hashlib.sha256("|".join(sorted(family)).encode()).hexdigest()[:24]
                for course_id in course_ids:
                    budget, _ = CourseSeatBudget.objects.get_or_create(
                        term=term,
                        course_id=course_id,
                        defaults={"seats": seats, "from_history": not bool(manual)},
                    )
                    budget.pool_key = pool
                    if budget.from_history:
                        budget.seats = seats
                    budget.save()
        self.stdout.write(
            f"Saved {len(source)} sourced sections; {created} created; "
            f"{relabelled} canonical course labels corrected. "
            f"Retained closed legacy CRNs: {', '.join(sorted(absent)) or 'none'}. "
            "Manual budgets preserved; older plans require regeneration."
        )

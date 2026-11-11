"""Read the embedded JSON only; never execute the supplied HTML or JavaScript."""

import hashlib
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import Section, Term
from workflow.models import CourseSeatBudget, SeatHeadroom


class Command(BaseCommand):
    help = "Import the EECE headroom HTML as sourced seat snapshots, preserving core records."

    def add_arguments(self, parser):
        parser.add_argument("file")
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--seed-budgets", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        raw = Path(options["file"]).read_bytes()
        match = re.search(r"const ALL=(.*?);\s*const TERMS", raw.decode("utf-8-sig"), re.S)
        if not match:
            raise CommandError("Embedded ALL JSON was not found.")
        data = json.loads(match[1])
        if options["apply"]:
            list(Term.objects.filter(name__in=data).order_by("pk").select_for_update())
        digest = hashlib.sha256(raw).hexdigest()
        matched = total = 0
        budgets = defaultdict(int)
        for term_name, rows in data.items():
            for row in rows:
                if len(row) != 10:
                    raise CommandError("Unexpected headroom row format.")
                crn, label, requests, enrolled, public, extra, room, size, left, note = row
                if enrolled != "" and enrolled - public != extra:
                    raise CommandError("Inconsistent enrollment figures.")
                section = (
                    Section.objects.filter(term__name=term_name, crn=crn)
                    .select_related("course")
                    .first()
                )
                if section and label != f"{section.course.code}-{section.number}":
                    section = None
                total += 1
                matched += bool(section)
                if section:
                    budgets[(section.term_id, section.course_id)] += max(0, extra or 0)
                if options["apply"]:
                    SeatHeadroom.objects.update_or_create(
                        term_name=term_name,
                        crn=crn,
                        defaults=dict(
                            section=section,
                            course_label=label,
                            request_count=requests,
                            enrolled=None if enrolled == "" else enrolled,
                            public_capacity=None if public == "" else public,
                            room=room,
                            room_capacity=None if size == "" else size,
                            seats_left=None if left == "" else left,
                            note=note,
                            source_digest=digest,
                            captured_on=date(2026, 10, 30),
                        ),
                    )
        if options["apply"] and options["seed_budgets"]:
            for (term_id, course_id), seats in budgets.items():
                CourseSeatBudget.objects.get_or_create(
                    term_id=term_id,
                    course_id=course_id,
                    defaults={"seats": seats, "from_history": True},
                )
            self.stdout.write(
                "Missing course budgets initialized from positive historical extras. "
                "Existing budgets preserved."
            )
        self.stdout.write(
            f"{total} source rows; {matched} matched existing semester/course/CRN. "
            + ("Snapshots saved." if options["apply"] else "Preview only.")
        )

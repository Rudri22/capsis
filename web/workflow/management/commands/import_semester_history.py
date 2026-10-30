"""Versioned imports of pseudonymous request, decision and final-registration history."""

import csv
import hashlib
import re
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core.models import Term
from workflow.history_models import (
    OUTCOMES,
    HistoricalBatch,
    HistoricalEnrollment,
    HistoricalOverride,
    HistoricalRequest,
)
from workflow.models import Offer, Plan

REQUEST_FIELDS = (
    "cross_listed_as",
    "requested_crn_as_submitted",
    "has_petition",
    "n_submissions",
    "staff_added",
    "has_student_note",
    "note_time_conflict",
    "note_graduating",
    "note_focus_area",
    "note_required_course",
)
DECISION_FIELDS = (
    "staff_status",
    "note_crn",
    "note_section",
    "note_new_section",
    "note_other_course",
    "note_conflict",
    "enrolled_crns",
    "has_override",
    "in_schedule_file",
    "section_from",
    "schedule_disagrees",
)


def value(value):
    if value in ("True", "False"):
        return value == "True"
    return value


def load_history(folder):
    tables, digest = {}, hashlib.sha256()
    for name in ("requests", "decisions", "enrollments", "enrollment_meetings", "overrides"):
        path = folder / f"{name}.csv"
        digest.update(name.encode() + path.read_bytes())
        with path.open(encoding="utf-8-sig", newline="") as stream:
            tables[name] = list(csv.DictReader(stream))
        for index, row in enumerate(tables[name], 2):
            if not re.fullmatch(r"S-[A-Za-z0-9-]{4,18}", row.get("student", "")):
                raise CommandError(f"{name} row {index}: expected an anonymized S- identifier.")
            if not re.fullmatch(r"\d{6}", row.get("term_code", "")):
                raise CommandError(f"{name} row {index}: invalid semester code.")
            if len(row.get("course", "")) > 20 or len(row.get("crn", "")) > 10:
                raise CommandError(f"{name} row {index}: course/CRN is too long.")
    decisions = {}
    for row in tables["decisions"]:
        key = row["term_code"], row["request_id"]
        if key in decisions or row["outcome"] not in OUTCOMES:
            raise CommandError("Duplicate decision key or unrecognized outcome.")
        if row["label_source"] not in ("", "staff_note", "schedule", "override"):
            raise CommandError("Unrecognized historical evidence source.")
        decisions[key] = row
    seen, identities = set(), set()
    for row in tables["requests"]:
        key = row["term_code"], row["request_id"]
        if key in seen or len(row["request_id"]) > 80:
            raise CommandError("Duplicate or invalid historical request key.")
        seen.add(key)
        decision = decisions.get(key)
        if not decision or (decision["student"], decision["course"]) != (
            row["student"],
            row["course"],
        ):
            raise CommandError("Each request must have one corresponding decision record.")
        identity = row["term_code"], row["student"], row["course"]
        if decision["outcome"] != "duplicate":
            if identity in identities:
                raise CommandError(
                    "Repeated student/course request in the same semester; "
                    "merge it or mark it as a duplicate in the source."
                )
            identities.add(identity)
        if len(row["major"]) > 40 or len(row["class_code"]) > 40:
            raise CommandError("Historical major/class label exceeds its field limit.")
        if row["start_time"] and parse_datetime(row["start_time"]) is None:
            raise CommandError("Invalid request timestamp; no date was inferred.")
    if seen != set(decisions):
        raise CommandError("Decision records reference requests absent from this import.")
    return tables, decisions, digest.hexdigest()


class Command(BaseCommand):
    help = "Preview/apply anonymized history without making new placement or email decisions."

    def add_arguments(self, parser):
        parser.add_argument("folder")
        parser.add_argument("--actor", default="admin1")
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            tables, decisions, digest = load_history(Path(options["folder"]))
        except (OSError, KeyError, ValueError) as exc:
            raise CommandError(f"Cannot read cleaned history: {exc}") from exc
        self.stdout.write(
            f"Validated {len(tables['requests'])} requests/decisions, "
            f"{len(tables['enrollments'])} final enrollments and "
            f"{len(tables['overrides'])} overrides."
        )
        term_codes = {r["term_code"] for rows in tables.values() for r in rows}
        terms = {
            t.code: t
            for t in Term.objects.filter(code__in=term_codes).order_by("pk").select_for_update()
        }
        if set(terms) != term_codes:
            raise CommandError("Import the corresponding semester inventories first.")
        if not options["apply"]:
            self.stdout.write("Preview only; nothing saved.")
            return
        actor = get_user_model().objects.get(username=options["actor"])
        for code, term in terms.items():
            existing = HistoricalBatch.objects.filter(term=term, digest=digest).first()
            if existing:
                HistoricalBatch.objects.filter(term=term, active=True).exclude(
                    pk=existing.pk
                ).update(active=False)
                existing.active = True
                existing.save(update_fields=["active"])
                self.stdout.write(f"{code}: same source already imported; history reused.")
                continue
            rows = {
                name: [r for r in data if r["term_code"] == code] for name, data in tables.items()
            }
            HistoricalBatch.objects.filter(term=term, active=True).update(active=False)
            batch = HistoricalBatch.objects.create(
                term=term,
                digest=digest,
                imported_by=actor,
                counts={name: len(data) for name, data in rows.items()},
            )
            records = []
            for row in rows["requests"]:
                decision = decisions[code, row["request_id"]]
                stamp = parse_datetime(row["start_time"]) if row["start_time"] else None
                if stamp and timezone.is_naive(stamp):
                    stamp = timezone.make_aware(stamp, ZoneInfo("Asia/Beirut"))
                records.append(
                    HistoricalRequest(
                        batch=batch,
                        source_id=row["request_id"],
                        student=row["student"],
                        course=row["course"],
                        major=row["major"],
                        class_code=row["class_code"],
                        error_type=row["error_type"],
                        requested_crn=row["requested_crn"],
                        submitted_at=stamp,
                        outcome=decision["outcome"],
                        placed_crn=decision["placed_crn"],
                        evidence_source=decision["label_source"],
                        confidence=decision["label_confidence"],
                        request_data={k: value(row[k]) for k in REQUEST_FIELDS},
                        decision_data={k: value(decision[k]) for k in DECISION_FIELDS},
                    )
                )
            HistoricalRequest.objects.bulk_create(records, batch_size=300)
            meetings = defaultdict(list)
            for row in rows["enrollment_meetings"]:
                meetings[row["student"], row["crn"]].append(
                    {k: row[k] for k in ("course", "days", "start_minute", "end_minute")}
                )
            HistoricalEnrollment.objects.bulk_create(
                [
                    HistoricalEnrollment(
                        batch=batch,
                        student=r["student"],
                        course=r["course"],
                        crn=r["crn"],
                        meetings=meetings[r["student"], r["crn"]],
                    )
                    for r in rows["enrollments"]
                ],
                batch_size=300,
            )
            HistoricalOverride.objects.bulk_create(
                [
                    HistoricalOverride(
                        batch=batch,
                        source_row=i,
                        student=r["student"],
                        course=r["course"],
                        crn=r["crn"],
                        code=r["override_code"],
                        used=r["used"] == "True",
                        activity_date=r["activity_date"],
                    )
                    for i, r in enumerate(rows["overrides"], 2)
                ],
                batch_size=300,
            )
            # Retire old simulation outputs; importing observations never approves or emails anyone.
            Plan.objects.filter(term=term, active=True).update(active=False)
            Offer.objects.filter(item__plan__term=term, active=True).update(active=False)
            self.stdout.write(
                f"{code}: {len(records)} historical requests loaded; "
                f"{len(rows['enrollments'])} final course enrollments; "
                f"{len(rows['overrides'])} override records. Previous history versions retained."
            )

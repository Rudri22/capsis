"""Registrar-compatible model input, separate from the website's timetable view."""

import io

from django.core.exceptions import ValidationError
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from . import department_schedules as schedules

DAYS = (
    ("MONDAY", "M"),
    ("TUESDAY", "T"),
    ("WEDNESDAY", "W"),
    ("THURSDAY", "R"),
    ("FRIDAY", "F"),
    ("SATURDAY", "S"),
    ("SUNDAY", "U"),
)
MEETING_GROUPS_PER_ROW = 5
HEADERS = [
    "ID",
    "CLASS",
    "MAJOR",
    "TERM_CODE_KEY",
    "CRN_KEY",
    "DEPT_CODE",
    "SUBJ_CODE",
    "CRSE_NUMBER",
] + [
    name
    for group in range(1, MEETING_GROUPS_PER_ROW + 1)
    for name in [
        f"BEGIN_TIME{group}",
        f"END_TIME{group}",
        *[f"{day}_IND{group}" for day, _ in DAYS],
    ]
]


def model_exports_ready(term):
    from .models import Audit

    batches = term.schedule_batches.filter(schedules__isnull=False).distinct()
    return batches.exists() and all(
        Audit.objects.filter(
            term=term,
            action="schedule_model_exported",
            data__batch=batch.pk,
            data__snapshot=batch.snapshot_id,
        ).exists()
        for batch in batches
    )


def model_id(schedule):
    return schedule.student.pseudonym if schedule.student else f"S-{schedule.student_key[:16]}"


def registration_rows(term_code, identifier, profile, crn, department, section, no_fixed_crns):
    if crn and section is None:
        raise ValidationError(f"CRN {crn} is missing from the saved RESIS catalog.")
    subject, number = section["course"].split(" ", 1) if section else ("", "")
    registration = dict(
        ID=identifier,
        CLASS=profile["class"],
        MAJOR=profile["major"],
        TERM_CODE_KEY=term_code,
        CRN_KEY=crn,
        DEPT_CODE=department,
        SUBJ_CODE=subject,
        CRSE_NUMBER=number,
    )
    meetings = section["meetings"] if section else []
    if section and not meetings and crn not in no_fixed_crns:
        raise ValidationError(f"Confirm the timing mode for CRN {crn} before exporting.")
    # Groups describe weekly times. Identical time slots share weekday columns.
    days_by_time = {}
    for meeting in meetings:
        time = (meeting["start"], meeting["end"])
        days_by_time.setdefault(time, set()).update(meeting["days"])
    groups = sorted(days_by_time.items())
    for offset in range(0, max(1, len(groups)), MEETING_GROUPS_PER_ROW):
        row = registration.copy()
        chunk = groups[offset : offset + MEETING_GROUPS_PER_ROW]
        for group, ((start, end), days) in enumerate(chunk, 1):
            for prefix, minute in (("BEGIN", start), ("END", end)):
                hhmm = minute // 60 * 100 + minute % 60
                row[f"{prefix}_TIME{group}"] = hhmm if hhmm >= 100 else f"{hhmm:04d}"
            for day, letter in DAYS:
                if letter in days:
                    row[f"{day}_IND{group}"] = letter
        yield [row.get(h) for h in HEADERS]


def saved_training_rows(term):
    """Build the pseudonymous workbook from confirmed registrations."""
    snapshot = term.resis_snapshots.first()
    imported = list(
        term.department_schedules.select_related("student")
        .prefetch_related("batch__snapshot")
        .order_by("student_key")
    )
    if not imported:
        raise ValidationError("Confirm the department registration import before exporting.")
    if not schedules.catalog_matches(imported, snapshot):
        raise ValidationError("RESIS changed. Validate and import the schedule file again.")
    catalog = {row["crn"]: row for row in snapshot.courses}
    replay_ids = {
        saved.pk: pseudonym for pseudonym, saved in schedules.reconstructed_schedules(term).items()
    }
    replay_digests = schedules.reconstruction_digests(term)
    registrations_by_batch = {}
    rows = []
    for saved in imported:
        counts = registrations_by_batch.setdefault(saved.batch_id, [saved.batch.snapshot_id, 0])
        if saved.batch.digest in replay_digests and saved.pk not in replay_ids:
            continue
        counts[1] += len(saved.crns)
        departments = saved.profile.get("department_codes", {})
        for crn in saved.crns or [""]:
            rows.extend(
                registration_rows(
                    term.code,
                    replay_ids.get(saved.pk) or model_id(saved),
                    saved.profile,
                    crn,
                    departments.get(crn, ""),
                    catalog.get(crn),
                    saved.batch.stats.get("no_fixed_crns", []),
                )
            )
    return rows, registrations_by_batch


def training_rows(raw, name, term, *, pseudonymous=False):
    """Build timetable rows from confirmed schedules and the original column values."""
    report = schedules.preview(raw, name, term)
    if report["issue_count"]:
        raise ValidationError(report["issues"])
    batch = (
        term.schedule_batches.filter(digest=report["digest"], snapshot_id=report["snapshot_id"])
        .select_related("snapshot")
        .first()
    )
    if not batch:
        raise ValidationError(
            "Import this file against the current RESIS catalog before exporting."
        )
    imported = {
        row.student_key: row
        for row in term.department_schedules.filter(batch=batch).select_related("student")
    }
    for record in report["records"]:
        saved = imported.get(record["key"])
        if not saved or sorted(saved.crns) != sorted(record["crns"]):
            raise ValidationError("Student schedules changed. Use the latest imported source file.")
    catalog = {row["crn"]: row for row in batch.snapshot.courses}
    originals = {}
    for _, row in schedules.read_rows(raw, name):
        key = schedules.student_key(row["id"])
        crn = schedules.scalar(row.get("crn"))
        originals.setdefault((key, crn), row)
    result = []
    for record in report["records"]:
        saved = imported[record["key"]]
        for crn in sorted(record["crns"]) or [""]:
            original = originals[(record["key"], crn)]
            result.extend(
                registration_rows(
                    term.code,
                    model_id(saved) if pseudonymous else schedules.scalar(original["id"]),
                    record["profile"],
                    crn,
                    schedules.scalar(original.get("deptcode")),
                    catalog.get(crn),
                    batch.stats.get("no_fixed_crns", []),
                )
            )
    return result


def workbook_bytes(rows, *, headers=HEADERS, title="Sheet1_Query"):
    book = Workbook(write_only=True)
    sheet = book.create_sheet(title)
    sheet.freeze_panes = "A2"
    sheet.append(headers)
    for values in rows:
        cells = []
        for value in values:
            cell = WriteOnlyCell(sheet, value="" if value is None else value)
            if value is None or isinstance(value, str):
                cell.data_type = "s"  # Identifiers and source labels are never Excel formulas.
            cells.append(cell)
        sheet.append(cells)
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()

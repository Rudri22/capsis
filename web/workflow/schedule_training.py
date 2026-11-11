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
    for group in range(1, 6)
    for name in [
        f"BEGIN_TIME{group}",
        f"END_TIME{group}",
        *[f"{day}_IND{group}" for day, _ in DAYS],
    ]
]


def training_rows(raw, name, term):
    """Raw IDs exist only in this request/download, not in normalized database rows."""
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
    imported = {row.student_key: row for row in term.department_schedules.filter(batch=batch)}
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
        for crn in sorted(record["crns"]) or [""]:
            original = originals[(record["key"], crn)]
            section = catalog.get(crn)
            subject, number = section["course"].split(" ", 1) if section else ("", "")
            row = dict.fromkeys(HEADERS)
            row.update(
                ID=schedules.scalar(original["id"]),
                CLASS=record["profile"]["class"],
                MAJOR=record["profile"]["major"],
                TERM_CODE_KEY=term.code,
                CRN_KEY=crn,
                DEPT_CODE=schedules.scalar(original.get("deptcode")),
                SUBJ_CODE=subject,
                CRSE_NUMBER=number,
            )
            meetings = section["meetings"] if section else []
            if section and not meetings and crn not in batch.stats.get("no_fixed_crns", []):
                raise ValidationError(f"Confirm the timing mode for CRN {crn} before exporting.")
            if len(meetings) > 5:
                raise ValidationError(
                    f"CRN {crn} has more than five meetings; this format cannot preserve them all."
                )
            for group, meeting in enumerate(meetings, 1):
                for prefix, key in (("BEGIN", "start"), ("END", "end")):
                    minute = meeting[key]
                    hhmm = minute // 60 * 100 + minute % 60
                    row[f"{prefix}_TIME{group}"] = hhmm if hhmm >= 100 else f"{hhmm:04d}"
                for day, letter in DAYS:
                    row[f"{day}_IND{group}"] = letter if letter in meeting["days"] else None
            result.append([row[h] for h in HEADERS])
    return result


def workbook_bytes(rows):
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Sheet1_Query")
    for values in [HEADERS, *rows]:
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

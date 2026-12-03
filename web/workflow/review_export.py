"""Completed department reviews, independent of page filters and pagination."""

import io
import math

from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.reporting_models import ExportLog

from . import demo_tree, services


def completed_rows(term, *, course="", request_type="capacity"):
    recommendations = demo_tree.results(term)
    records = demo_tree.review_records(term)
    rows = term.requests.select_related("student", "course", "submission").order_by(
        "course__code", "student__pseudonym", "pk")
    if request_type != "all":
        rows = rows.filter(error_type="capacity")
    if course:
        rows = rows.filter(course__code=course)
    rows = list(rows)
    assigned = demo_tree.assigned_sections(term, recommendations, records)
    sections = {section.pk: section for section in term.sections.select_related("course")}
    for row in rows:
        record = records.get(row.pk, {})
        selected = sections.get(assigned.get(row.pk))
        if (str(row.pk) not in recommendations or type(record.get("agreed")) is not bool
                or (record["agreed"] and (not selected or selected.course_id != row.course_id))):
            return [], False
    return [(row, records[row.pk], sections.get(assigned.get(row.pk))) for row in rows], bool(rows)


def workbook_response(term, actor, rows, *, course=""):
    book = Workbook()
    sheet = book.active
    sheet.title = "Department decisions"
    book.properties.title = f"{term.name} - department request decisions"
    book.properties.description = "Department review decisions; not official student registration."
    headers = ["Student", "Major", "Class", "Course", "Requested sections", "Requested CRNs",
               "Decision", "Given section", "Given CRN", "Department note", "Condition"]
    widths = [21, 15, 12, 17, 24, 22, 16, 18, 16, 55, 45]
    sheet.append(headers)
    sections = {section.pk: section for section in term.sections.all()}
    for row, record, given in rows:
        requested = sorted((sections[pk] for pk in services.preferred_section_ids(row)
                            if pk in sections), key=lambda section: section.crn)
        answers = {answer.get("id"): answer.get("value")
                   for answer in getattr(getattr(row, "submission", None), "answers", [])}
        requested_label = "\n".join(f"Section {section.number}" for section in requested)
        requested_label = requested_label or (
            "Any section" if answers.get("any_section") == "yes" else "Not specified")
        drop = record.get("drop") if record["agreed"] else None
        sheet.append([
            row.student.pseudonym, row.student.major, row.student.class_code,
            row.course.code, requested_label, "\n".join(section.crn for section in requested),
            "Accepted" if record["agreed"] else "Rejected",
            f"Section {given.number}" if record["agreed"] and given else "",
            given.crn if record["agreed"] and given else "", record.get("reason", ""),
            (f"Drop {drop['course']} - Section {drop['section']} - CRN {drop['crn']}"
             if drop else ""),
        ])
        lines = 1
        for cell, width in zip(sheet[sheet.max_row], widths, strict=True):
            if isinstance(cell.value, str):
                cell.data_type = "s"  # Free-text notes and identifiers must never become formulas.
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.font = Font(name="Calibri", size=11)
            lines = max(lines, sum(max(1, math.ceil(len(line) / (width - 2)))
                                   for line in str(cell.value or "").split("\n")))
        sheet.row_dimensions[sheet.max_row].height = min(409, max(30, lines * 15 + 8))
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="820037")
        cell.font = Font(name="Calibri", size=11, color="FFFFFF", bold=True)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 32
    for index, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "E2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.print_title_rows = "1:1"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    stream = io.BytesIO()
    book.save(stream)
    book.close()
    ExportLog.objects.create(actor=actor, term=term, file_format="xlsx", row_count=len(rows))
    response = HttpResponse(stream.getvalue(), content_type=(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
    label = course.replace(" ", "-") if course else "All-courses"
    response["Content-Disposition"] = (
        f'attachment; filename="{term.code}-{label}-Department-decisions.xlsx"')
    return response

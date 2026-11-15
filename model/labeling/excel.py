"""Excel view of the checklist labels: Read me, Field guide (formula counts), Labels."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

FONT = "Arial"

GUIDE = [  # section, field (counted), level, source, how it is filled
 ("1 Priority", "graduating_this_term", "request", "student-reported",
  "Fall note says graduating -> 1. Not asked otherwise: blank, never 0."),
 ("1 Priority", "course_required_for_graduation", "request", "-", "Not recorded: blank."),
 ("1 Priority", "missing_course_delays_graduation", "request", "-", "Not recorded: blank."),
 ("1 Priority", "course_required_for_major", "request", "catalogue 2025-26",
  "Required course of the student's major in the catalogue. Blank when the major is unknown or other."),
 ("1 Priority", "course_unlocks_later_courses", "request", "catalogue 2025-26 (derived)",
  "1 = a required course of the major lists it as a prerequisite (the student cannot have passed "
  "that course yet); 0 = no course of the major needs it; blank = only electives need it, or the "
  "course is not in the catalogue."),
 ("1 Priority", "missing_course_delays_progression", "request", "-",
  "Needs the student's transcript and plan: blank."),
 ("1 Priority", "repeating_course", "request", "student note / registrar",
  "Fall note says repeating, checked by hand; or the course was in the student's Spring 2024-25 "
  "final schedule (none found). Otherwise blank."),
 ("1 Priority", "repeat_required_for_progression", "request", "-", "Not recorded: blank."),
 ("1b Inferred", "graduating_this_term_inferred", "request", "ESTIMATE: request-time schedule",
  "1 = the student holds EECE 502 (second half of the Final Year Project) in the requested term. "
  "Otherwise blank. Not staff-verified; test the model with and without."),
 ("1b Inferred", "graduating_next_term_inferred", "request", "ESTIMATE: request-time schedule",
  "1 = the student holds EECE 501 (first half of the Final Year Project). Otherwise blank."),
 ("1b Inferred", "course_required_for_graduation_inferred", "request",
  "ESTIMATE: schedule + catalogue",
  "For students inferred to graduate this term: 1 = the course is required in their major; 0 = it "
  "does not count for their major; blank = an elective, or not graduating. Also used for "
  "missing_course_delays_graduation_inferred."),
 ("1b Inferred", "missing_course_delays_progression_inferred", "request",
  "ESTIMATE: catalogue + form year",
  "1 = required course, the student is at or past its study-plan year, and later required courses "
  "need it; 0 = the course does not count for the major, or the student takes it ahead of plan; "
  "otherwise blank."),
 ("2 Year/major", "year_e1", "request", "student-reported (form)",
  "Group year_e1 ... year_graduate: one 1 per request from the form's year (GR and PhD = "
  "graduate). Whole group blank when the year is unknown."),
 ("2 Year/major", "major_cce", "request", "student-reported (form)",
  "Group major_cce ... major_other: one 1 per request from the form's major. Whole group blank "
  "when the major is unknown."),
 ("3 Eligibility", "prerequisites_met", "request", "registration error / catalogue",
  "0 when the registration error was a prerequisite error, or the student asked for the course's "
  "own prerequisite the same term. Otherwise blank (no transcript)."),
 ("3 Eligibility", "major_restriction_met", "request", "registration error",
  "0 for a major restriction error; otherwise blank."),
 ("3 Eligibility", "class_restriction_met", "request", "registration error / catalogue + form year",
  "0 for a class restriction error, or a senior-standing course with the student below E4; 1 for "
  "a senior-standing course with the student E4 or above; otherwise blank."),
 ("3 Eligibility", "petition_submitted", "request", "student-reported (form)",
  "From the form's petition answer. Blank for staff-typed rows. Submitted is not approved."),
 ("3 Eligibility", "relevant_exception_approved", "request", "-",
  "Also eligibility_verified, graduation_need_verified: no staff verification recorded, blank."),
 ("4 Timetable", "already_registered_in_course", "request", "-",
  "Also request_is_section_change. Blank on purpose: the reconstructed schedules pick up later "
  "changes in the requested course (12 students 'held' the section they asked for although staff "
  "rejected or moved them). The old forms did not ask; the new form does."),
 ("4 Timetable", "candidate_is_requested_section", "candidate", "student-reported (form)",
  "The section named on the form."),
 ("4 Timetable", "schedule_verified", "request", "department rule 2 Nov 2026",
  "1 = a request-time schedule exists (final schedule minus granted sections); 0 = no schedule."),
 ("4 Timetable", "candidate_fits_schedule", "candidate", "request-time schedule",
  "1 = no clash with the student's other courses (the requested course left out); 0 = clash; "
  "blank = no schedule, or NEW."),
 ("4 Timetable", "another_section_fits", "candidate", "request-time schedule",
  "Another listed section of the course is clash-free. Blank without a schedule."),
 ("4 Timetable", "equivalent_course_available", "candidate", "-", "Not recorded: blank."),
 ("4 Timetable", "requires_schedule_change", "candidate", "request-time schedule",
  "1 when the candidate clashes (placing the student means moving another course); 0 when it fits."),
 ("5 Capacity", "candidate_offered_this_term", "candidate", "RESIS",
  "1 = in the term's RESIS inventory; 0 = in the department schedule but not RESIS; blank for NEW."),
 ("5 Capacity", "course_budget_available", "candidate", "-",
  "Also course_budget_remaining: past course budgets were not recorded, blank."),
 ("5 Capacity", "section_room_available", "candidate", "RESIS rooms + department rule",
  "Also shared_room_available: room places left at request time > 0 (shared rooms counted as one "
  "room). Numbers in *_places_remaining."),
 ("5 Capacity", "section_allows_additions", "candidate", "-", "Policy not recorded: blank."),
 ("5 Capacity", "candidate_less_full_than_alternatives", "candidate", "derived",
  "1 = occupancy rate (seats held at request time / published cap) lower than every other "
  "clash-free listed section; blank when there is no feasible alternative."),
 ("6 Labels", "request_approved", "request", "staff decision (label)",
  "1 = placed; 0 = rejected. Label only, never an input."),
 ("6 Labels", "candidate_section_assigned", "candidate", "staff decision (label)",
  "The option staff chose. Label only, never an input."),
 ("6 Labels", "reason_graduation", "request", "-",
  "All reason_* columns: not recorded in the old data, so blank, as the checklist requires."),
]


def write_workbook(labels: pd.DataFrame, path: str | Path) -> None:
    """Read me, Field guide (1 / 0 / blank counted with formulas) and Labels sheets."""
    L = labels.copy()
    L.insert(6, "first_row_of_request", (~L["request_id"].duplicated()).astype(int))
    bold = Font(name=FONT, bold=True)
    fill = PatternFill("solid", start_color="DCE6F1")
    wb = Workbook()
    ov = wb.active
    ov.title = "Read me"
    notes = [
        ("CAP-SIS: department checklist labels, development terms", True), ("", False),
        ("Spring 2024-25 and Fall 2025-26 only; the locked test term is not read. Students appear only "
         "as pseudonyms. Local file: do not upload, share or commit.", False),
        ("One row per request x candidate section (NEW = open a new section): 645 usable requests, "
         "2,975 rows.", False),
        ("Blank = unknown or not applicable, never 0. Reason labels stay blank: the old records do not "
         "say why staff decided.", False),
        ("Student answers are claims, not verified facts. request_approved and "
         "candidate_section_assigned are labels: never use them, or any reason_* column, as inputs.", False),
        ("Request-level fields repeat on every row of a request; the Field guide counts them once per "
         "request (first_row_of_request = 1).", False),
        ("Columns ending in _inferred are estimates from the request-time schedule and the catalogue "
         "(e.g. holding EECE 502 = graduating this term). They are kept apart from the checklist's "
         "evidence-only columns, are never inferred from staff decisions, and need staff checking on a "
         "sample before they are trusted.", False),
    ]
    for text, b in notes:
        ov.append([text])
        ov.cell(ov.max_row, 1).font = Font(name=FONT, bold=b, size=13 if b else 11)
    ov.column_dimensions["A"].width = 150

    ws = wb.create_sheet("Labels")
    ws.append(list(L.columns))
    for row in L.itertuples(index=False):
        ws.append([None if isinstance(v, float) and np.isnan(v) else
                   (v.item() if hasattr(v, "item") else v) for v in row])
    for c in ws[1]:
        c.font, c.fill = bold, fill
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for i, name in enumerate(L.columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, len(name) * 0.9), 28)
    ws.freeze_panes = "H2"
    tab = Table(displayName="Labels", ref=f"A1:{get_column_letter(L.shape[1])}{len(L) + 1}")
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(tab)

    n = len(L) + 1
    col = {c: get_column_letter(i + 1) for i, c in enumerate(L.columns)}
    first = f"Labels!${col['first_row_of_request']}$2:${col['first_row_of_request']}${n}"
    gd = wb.create_sheet("Field guide", 1)
    gd.append(["Section", "Field", "Level", "Source", "How it is filled", "1", "0", "Blank", "Counted over"])
    for c in gd[1]:
        c.font, c.fill = bold, fill
    for sec, field, level, src, how in GUIDE:
        rng = f"Labels!${col[field]}$2:${col[field]}${n}"
        if level == "request":
            cnt = [f"=COUNTIFS({rng},1,{first},1)", f"=COUNTIFS({rng},0,{first},1)",
                   f'=COUNTIFS({rng},"",{first},1)']
            over = "requests"
        else:
            cnt = [f"=COUNTIF({rng},1)", f"=COUNTIF({rng},0)", f"=COUNTBLANK({rng})"]
            over = "request x candidate rows"
        gd.append([sec, field, level, src, how, *cnt, over])
    for row in gd.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name=FONT)
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for letter, w in zip("ABCDEFGHI", (13, 36, 10, 26, 90, 8, 8, 8, 22), strict=True):
        gd.column_dimensions[letter].width = w
    gd.freeze_panes = "C2"
    wb.save(path)

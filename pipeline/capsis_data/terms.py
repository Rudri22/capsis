"""Per-term configuration: the ONLY place where terms differ.

Each term names its files, which sheet is the master list of form submissions, which sheets
are summaries to skip, and where the section schedule's header row is. Everything after
reading (cleaning, pseudonyms, decisions, features) is shared code, so a new term is a new
entry here and nothing else.

Term codes follow AUB Banner: YYYY10 = Fall of the academic year ending YYYY,
YYYY20 = Spring. E.g. 202610 = Fall 2025-26, 202620 = Spring 2025-26.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Form:
    file: str  # glob pattern inside the term folder
    master: str  # sheet holding every submission
    skip: tuple[str, ...] = ()  # summary or copy sheets that are not per-course tabs
    is_lab: bool = False


@dataclass(frozen=True)
class Term:
    code: str
    academic_year: str
    term_type: str  # "fall" or "spring"
    folder: str
    forms: tuple[Form, ...]
    schedule: str
    overrides: str
    student_schedule: str
    rooms: str | None = None
    schedule_header_row: int = 3  # 0-based row index of the header in the section schedule
    # Sections renumbered between the request period and the schedule export: old CRN -> new.
    crn_aliases: dict[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = field(default=())

    @property
    def label(self) -> str:
        return f"{self.term_type.title()} {self.academic_year}"


TERMS: dict[str, Term] = {
    "202520": Term(
        code="202520",
        academic_year="2024-25",
        term_type="spring",
        folder="DataSet - 2024-2025",
        forms=(
            # "Sheet1" is an early snapshot and "430-" a copy of the full master "Sheet1 (2)".
            Form(
                "Spring 2024-2025 registration - UG EECE courses all Levels(1-273).xlsx",
                master="Sheet1 (2)",
                skip=("Sheet1", "430-"),
            ),
            Form(
                "Spring 2024-2025 registration - UG EECE Labs(1-64).xlsx",
                master="Sheet1",
                is_lab=True,
            ),
        ),
        schedule="Schedule 202520.xlsx",
        overrides="Overrides Not Used 202520.xlsx",
        student_schedule="Student Schedule 202520.xlsx",
        notes=("The folder also holds byte-identical copies of three files; they are ignored.",),
    ),
    "202620": Term(
        code="202620",
        academic_year="2025-26",
        term_type="spring",
        folder="DataSet - 2025-2026",
        forms=(
            Form("Spring 2025-2026 registration - EECE courses_*(1-246).xlsx", master="Sheet1"),
            Form(
                "Spring 2025-2026 registration - EECE Labs_*(1-79).xlsx",
                master="Sheet",
                is_lab=True,
            ),
        ),
        schedule="202620 schedule.xlsx",
        overrides="Overrides Not Used.xlsx",
        student_schedule="Student schedule.xlsx",
        rooms="Rooms 202620.xlsx",
    ),
    "202610": Term(
        code="202610",
        academic_year="2025-26",
        term_type="fall",
        folder="DataSet - FALL",
        forms=(
            # "22.5.25" is the full master (481); "Capacity" is an earlier subset, "Stats" a pivot.
            Form(
                "Fall 2025-2026 registration - EECE courses_*(1-465)*.xlsx",
                master="22.5.25",
                skip=("Capacity", "Stats"),
            ),
            Form(
                "Fall 2025-2026 registration - EECE Labs_*(1-94).xlsx",
                master="Sheet1",
                skip=("Sheet 2",),
                is_lab=True,
            ),
        ),
        schedule="Fall 202610 Schedule.xlsx",
        overrides="Overrides Not Used-202610.xlsx",
        student_schedule="Student course schedule 202610.xlsx",
        # EECE 442 sections 1-4 were renumbered 5-8 before the 23.6.25 export. Students placed in
        # 11389 / 11390 ended up in 13652 / 13653 (8 of 9 and 8 of 8); 11388 -> 13651 and
        # 11391 -> 13654 follow the same order (11391's students spread over 13652-13654).
        crn_aliases={"11388": "13651", "11389": "13652", "11390": "13653", "11391": "13654"},
        notes=(
            "EECE 442 CRNs 11388-11391 renamed to 13651-13654 "
            "(see crn_aliases; 11391 least certain).",
        ),
    ),
    "202710": Term(
        code="202710",
        academic_year="2026-27",
        term_type="fall",
        folder="DataSet - FALL",
        forms=(
            Form("Fall 2026-2027 registration - EECE courses_*(1-116).xlsx", master="Sheet1"),
            Form(
                "Fall 2026-2027 registration - EECE Labs_*(1-115).xlsx",
                master="Sheet1",
                is_lab=True,
            ),
        ),
        schedule="Fall 202710 Schedule.xlsx",
        overrides="Overrides Not Used - 8.9.26.xlsx",
        student_schedule="Student Course Schedule 202710.xlsx",
        notes=("Term in progress: schedule exported 28.8.26, overrides 8.9.26.",),
    ),
}

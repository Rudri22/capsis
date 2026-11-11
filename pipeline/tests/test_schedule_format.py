"""Registrar meeting groups retain Sunday and 24-hour times in the model input."""

from types import SimpleNamespace

import pandas as pd

from capsis_data import build


def test_all_five_registrar_meeting_groups_and_sunday_are_read(monkeypatch):
    row = {
        "ID": "202500001",
        "CRN_KEY": "12345",
        "SUBJ_CODE": "EECE",
        "CRSE_NUMBER": "310",
        "CLASS": "E2",
        "MAJOR": "ECMP",
    }
    for group, (day, code) in enumerate(
        [("MONDAY", "M"), ("TUESDAY", "T"), ("WEDNESDAY", "W"), ("THURSDAY", "R"), ("SUNDAY", "U")],
        1,
    ):
        row.update(
            {f"BEGIN_TIME{group}": 1700, f"END_TIME{group}": 1815, f"{day}_IND{group}": code}
        )
    monkeypatch.setattr(build, "find", lambda *args: "unused.xlsx")
    monkeypatch.setattr(build, "sheet_names", lambda *args: ["Sheet1_Query"])
    monkeypatch.setattr(build, "read_sheet", lambda *args, **kwargs: pd.DataFrame([row]))
    term = SimpleNamespace(
        student_schedule="unused.xlsx", code="202620", academic_year="2025-2026", term_type="spring"
    )
    enrollments, meetings, _ = build.build_enrollments(term, ".", lambda _: "S-test")
    assert len(enrollments) == 1 and len(meetings) == 5
    assert set(meetings.days) == set("MTWRU")
    assert set(meetings.start_minute) == {1020} and set(meetings.end_minute) == {1095}

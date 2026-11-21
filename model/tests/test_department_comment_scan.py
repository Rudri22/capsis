"""Source coverage regressions: extra columns and both native comment formats."""

import importlib.util
import json
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import openpyxl
import pandas as pd
from openpyxl.comments import Comment


def scanner():
    path = Path(__file__).resolve().parents[1] / "input_review/inspect_department_comments.py"
    spec = importlib.util.spec_from_file_location("department_comment_review", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_native_excel_note_keeps_cell_author_and_does_not_invent_time(tmp_path):
    module = scanner()
    path = tmp_path / "notes.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.title = "Review"
    workbook.active["F2"].comment = Comment("Expected graduation this semester", "Department reviewer")
    workbook.save(path)
    comments, warnings = module.native_comments(path)
    assert warnings == []
    assert len(comments) == 1
    assert comments[0]["source_sheet"] == "Review"
    assert comments[0]["source_cell"] == "F2"
    assert comments[0]["comment_author"] == "Department reviewer"
    assert comments[0]["comment_recorded_at"] == ""


def test_threaded_comment_preserves_recorded_time_and_author_metadata(tmp_path):
    module = scanner()
    path = tmp_path / "threaded.xlsx"
    parts = {
        "xl/workbook.xml": '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Review" sheetId="1" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/_rels/sheet1.xml.rels": '<Relationships><Relationship Type="threadedComment" Target="../threadedComments/threadedComment1.xml"/></Relationships>',
        "xl/threadedComments/threadedComment1.xml": '<ThreadedComments><threadedComment ref="B3" personId="p1" dT="2025-05-01T08:00:00Z"><text>Graduating this semester</text></threadedComment></ThreadedComments>',
        "xl/persons/person.xml": '<personList><person id="p1" displayName="Department reviewer"/></personList>',
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    comments, warnings = module.native_comments(path)
    assert warnings == []
    assert comments[0]["source_kind"] == "threaded_excel_comment"
    assert comments[0]["source_cell"] == "B3"
    assert comments[0]["comment_author"] == "Department reviewer"
    assert comments[0]["comment_recorded_at"] == "2025-05-01T08:00:00Z"


def test_extra_unnamed_and_structured_graduation_columns_are_retained(tmp_path):
    module = scanner()
    source_run, clean, raw, out = (tmp_path / name for name in ("source", "clean", "raw", "review"))
    for path in (source_run, clean, raw):
        path.mkdir()
    index = pd.Index([f"r{i}" for i in range(930)], name="request_id")
    frame = pd.DataFrame({"term_code": 202610, "student": "S-private", "course": "EECE 330"}, index=index)
    requests = frame.reset_index().assign(form="courses")
    start = datetime(2025, 5, 1, 9)
    requests["start_time"] = [start + timedelta(minutes=i) for i in range(930)]
    requests["completion_time"] = requests.start_time + timedelta(seconds=30)
    joblib.dump(frame, source_run / "features.joblib")
    requests.to_csv(clean / "requests.csv", index=False)
    manifest = {"features_sha256": module.sha256(source_run / "features.joblib"),
                "source_and_code_sha256": {str(clean / "requests.csv"): module.sha256(clean / "requests.csv")}}
    (source_run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "22.5.25"
    sheet.append(["ID number", "Course no.", "Start time", "Completion time", "Notes", "Column1", None, "Graduating this term", "Total points"])
    sheet.append(["private-id", "EECE 330", start, start + timedelta(seconds=30),
                  "It is my last semester", "Graduation checked", "grad this fall", 1, "Graduation application checked"])
    sheet["F2"].comment = Comment("Expected graduation this term", "Department reviewer")
    extra = workbook.create_sheet("Extra remarks")
    extra["C2"] = "Graduation application to review"
    workbook.save(raw / "Fall 2025-2026 registration - EECE courses_test(1-465).xlsx")

    module.inspect(source_run, raw, out)
    candidates = pd.read_csv(out / "graduation_candidates.csv")
    assert {"F2", "G2", "H2", "I2"} <= set(candidates.source_cell)
    assert "form_field_context_authorship_unverified" in set(candidates.source_kind)
    assert "Graduating this term" in set(candidates.source_column)
    assert "unstructured_context_authorship_unverified" in set(candidates.source_kind)
    assert "native_excel_note" in set(candidates.source_kind)
    assert "graduating_this_term" not in candidates.columns
    assert not (out / "graduation_labels.csv").exists()
    receipt = json.loads((out / "manifest.json").read_text())
    assert receipt["label_changes"] is False
    assert receipt["training_performed"] is False
    assert receipt["source_sha256_before"] == receipt["source_sha256_after"]

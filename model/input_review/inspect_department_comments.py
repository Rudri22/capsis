"""Inspect staff/extra columns and native Excel comments. Does not label or train."""

import argparse
import json
import posixpath
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET

import joblib
import openpyxl
import pandas as pd

WORK = Path(__file__).resolve().parent
MODEL = WORK.parent
REPO = MODEL.parent
sys.path.insert(0, str(MODEL))
sys.path.insert(0, str(REPO / "pipeline"))

from capsis_data.build import FORM_FIELDS  # noqa: E402
from capsis_data.terms import TERMS  # noqa: E402

from capsis_model.checklist_inputs import sha256  # noqa: E402
from capsis_model.data import DEV_TERMS  # noqa: E402

GRADUATION = re.compile(
    r"\bgrad\w*\b|\b(?:last|final)\s+(?:term|semester|year)\b|"
    r"\b(?:finish\w*|complet\w*|remain\w*)\b.{0,45}\b(?:degree|credit\w*|requirement\w*)\b",
    re.I,
)
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
OFFICE_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def key(term, course, form, start, completion):
    """Link only complete course/form/submission-time metadata; never infer identities."""
    start = pd.to_datetime(start, errors="coerce", utc=True)
    completion = pd.to_datetime(completion, errors="coerce", utc=True)
    if pd.isna(start) or pd.isna(completion):
        return None
    return int(term), str(course), form, start, completion


def normalize(value):
    return re.sub(r"\s+", " ", str(value).strip().casefold()).translate(
        str.maketrans({"\u2018": "'", "\u2019": "'"})
    )


def resolve_part(base, target):
    return target.lstrip("/") if target.startswith("/") else posixpath.normpath(
        posixpath.join(posixpath.dirname(base), target)
    )


def native_comments(path):
    """Read legacy notes and threaded comments directly, including recorded timestamps."""
    result, warnings = [], []
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        sheet_parts = {r.attrib["Id"]: resolve_part("xl/workbook.xml", r.attrib["Target"])
                       for r in relationships}
        persons = {}
        for name in names:
            if "person" in name.lower() and name.endswith(".xml"):
                for item in ET.fromstring(archive.read(name)).iter():
                    if item.tag.split("}")[-1] == "person":
                        persons[item.attrib.get("id", "")] = item.attrib.get("displayName", "")
        processed = set()
        for sheet in book.findall("s:sheets/s:sheet", NS):
            part = sheet_parts.get(sheet.attrib.get(OFFICE_REL))
            if not part:
                continue
            relpath = posixpath.join(posixpath.dirname(part), "_rels", posixpath.basename(part) + ".rels")
            if relpath not in names:
                continue
            for relationship in ET.fromstring(archive.read(relpath)):
                relation_type = relationship.attrib.get("Type", "").lower()
                if "comment" not in relation_type:
                    continue
                target = resolve_part(part, relationship.attrib["Target"])
                if target not in names:
                    warnings.append(f"Missing related comment part: {target}")
                    continue
                processed.add(target)
                root = ET.fromstring(archive.read(target))
                authors = ["".join(a.itertext()) for a in root.findall("s:authors/s:author", NS)]
                for item in root.iter():
                    tag = item.tag.split("}")[-1]
                    if tag not in ("comment", "threadedComment"):
                        continue
                    text_nodes = [n for n in item if n.tag.split("}")[-1] == "text"]
                    text = "".join("".join(n.itertext()) for n in text_nodes)
                    if not text.strip():
                        continue
                    author = persons.get(item.attrib.get("personId", ""), "")
                    if tag == "comment":
                        author_id = item.attrib.get("authorId", "")
                        author = authors[int(author_id)] if author_id.isdigit() and int(author_id) < len(authors) else ""
                    result.append({"source_sheet": sheet.attrib["name"], "source_cell": item.attrib.get("ref", ""),
                                   "source_kind": "threaded_excel_comment" if tag == "threadedComment" else "native_excel_note",
                                   "comment_author": author, "comment_recorded_at": item.attrib.get("dT", ""),
                                   "source_text": text})
        comment_parts = {name for name in names if name.endswith(".xml") and
                         (re.search(r"(?:^|/)comments\d*\.xml$", name, re.I)
                          or "/comments/" in name.lower() or "threadedcomments/" in name.lower())}
        for part in sorted(comment_parts - processed):
            warnings.append(f"Comment part not linked to a parsed sheet: {part}")
    return result, warnings


def locate(raw_root, config, pattern):
    matches = list(raw_root.glob(pattern))
    nested = raw_root / config.folder
    if nested.is_dir():
        matches += list(nested.glob(pattern))
    matches = sorted(set(p.resolve() for p in matches))
    if len(matches) > 1:
        raise ValueError(f"More than one source matches {pattern}; choose the intended export.")
    return matches[0] if matches else None


def inspect(source_run, raw_root, out):
    if out.exists():
        raise ValueError(f"Review already exists at {out}; no files overwritten.")
    source = json.loads((source_run / "manifest.json").read_text(encoding="utf-8"))
    feature_path = source_run / "features.joblib"
    if sha256(feature_path) != source["features_sha256"]:
        raise ValueError("Frozen cohort changed.")
    frame = joblib.load(feature_path)
    if len(frame) != 930 or not frame.index.is_unique or not frame.term_code.isin(DEV_TERMS).all():
        raise ValueError("Expected the original development cohort only.")
    request_path = next(Path(p) for p in source["source_and_code_sha256"]
                        if Path(p).name == "requests.csv" and Path(p).parent.name == "clean")
    if sha256(request_path) != source["source_and_code_sha256"][str(request_path)]:
        raise ValueError("Cleaned requests changed; reconcile before linking comments.")
    requests = pd.read_csv(request_path, low_memory=False)
    requests = requests.loc[requests.term_code.isin(DEV_TERMS)].set_index("request_id").loc[frame.index]
    lookup = defaultdict(list)
    for rid, row in requests.iterrows():
        k = key(row.term_code, row.course, row.form, row.start_time, row.completion_time)
        if k is not None:
            lookup[k].append(rid)
    hashes = {str(feature_path): sha256(feature_path), str(request_path): sha256(request_path),
              str(Path(__file__).resolve()): sha256(Path(__file__).resolve())}
    rows, coverage, warnings, seen = [], [], [], set()
    for term in DEV_TERMS:
        config = TERMS[str(term)]
        sources = [(f.file, "request", f) for f in config.forms]
        sources += [(pattern, kind, None) for pattern, kind in
                    ((config.schedule, "section_schedule"), (config.student_schedule, "student_schedule"),
                     (config.overrides, "overrides"), (config.rooms, "rooms")) if pattern]
        for pattern, kind, form in sources:
            path = locate(raw_root, config, pattern)
            if path is None:
                coverage.append({"term_code": term, "source_kind": kind, "pattern": pattern,
                                 "status": "original_workbook_unavailable"})
                continue
            if path in seen:
                continue
            seen.add(path)
            hashes[str(path)] = sha256(path)
            sheet_rows, master_notes = {}, defaultdict(set)
            scanned_columns, annotations = set(), 0
            if form is not None:
                workbook = openpyxl.load_workbook(path, read_only=False, data_only=True)
                try:
                    ordered = sorted(workbook.worksheets, key=lambda ws: ws.title != form.master)
                    for sheet in ordered:
                        header, header_row = None, None
                        for row in sheet.iter_rows(min_row=1, max_row=12):
                            if any(str(c.value).strip() == "ID number" for c in row):
                                header = {c.column: str(c.value).strip() if c.value is not None else f"<col{c.column}>" for c in row}
                                header_row = row[0].row
                                break
                        if header is None:
                            # Summary/extra sheets may hold a graduation remark outside a form table.
                            for cells in sheet.iter_rows():
                                for cell in cells:
                                    if isinstance(cell.value, str) and GRADUATION.search(cell.value):
                                        rows.append({"term_code": term, "request_id": "", "source_file": path.name,
                                                     "source_sheet": sheet.title, "source_cell": cell.coordinate,
                                                     "source_column": "unstructured sheet context", "source_kind": "unstructured_context_authorship_unverified",
                                                     "comment_author": "", "comment_recorded_at": "", "text_matches_student_note": False,
                                                     "graduation_topic": True, "source_text": cell.value})
                            continue
                        by_name = {name: col for col, name in header.items()}
                        is_master = sheet.title == form.master
                        for row in sheet.iter_rows(min_row=header_row + 1, max_col=sheet.max_column):
                            values = {c.column: c.value for c in row}
                            raw_course = values.get(by_name.get("Course no."))
                            course = re.search(r"\b([A-Z]{3,4})\s*(\d{3}[A-Z]?)\b", str(raw_course or "").upper())
                            k = key(term, course[1] + " " + course[2], "labs" if form.is_lab else "courses",
                                    values.get(by_name.get("Start time")), values.get(by_name.get("Completion time"))) if course else None
                            matches = lookup.get(k, [])
                            rid = matches[0] if len(matches) == 1 else ""
                            sheet_rows[(sheet.title, row[0].row)] = (k, rid)
                            note_col = by_name.get("Notes")
                            master_note = values.get(note_col)
                            if is_master and k is not None and isinstance(master_note, str) and master_note.strip():
                                master_notes[k].add(normalize(master_note))
                            for cell in row:
                                name = header.get(cell.column, f"<col{cell.column}>")
                                if normalize(name) in {"id", "id number", "name", "email", "student id"}:
                                    continue
                                form_context = normalize(name) in FORM_FIELDS and name not in ("Notes", "Quiz feedback")
                                if form_context and not GRADUATION.search(str(cell.value or "")):
                                    continue
                                scanned_columns.add((sheet.title, name))
                                value = cell.value
                                if value is None or not str(value).strip():
                                    continue
                                text = str(value).strip()
                                copied = k is not None and normalize(text) in master_notes.get(k, set())
                                category = ("form_field_context_authorship_unverified" if form_context else
                                            "student_master_notes" if is_master and name == "Notes" else
                                            "text_matches_student_note" if copied else "staff_column_candidate_authorship_unverified")
                                rows.append({"term_code": term, "request_id": rid, "source_file": path.name,
                                             "source_sheet": sheet.title, "source_cell": cell.coordinate, "source_column": name,
                                             "source_kind": category, "comment_author": "", "comment_recorded_at": "",
                                             "text_matches_student_note": copied,
                                             "graduation_topic": bool(GRADUATION.search(text) or GRADUATION.search(name)), "source_text": text})
                                annotations += 1
                finally:
                    workbook.close()
            comments, part_warnings = native_comments(path)
            warnings += [{"file": path.name, "warning": warning} for warning in part_warnings]
            for comment in comments:
                coordinate = re.search(r"(\d+)$", comment["source_cell"])
                k, rid = sheet_rows.get((comment["source_sheet"], int(coordinate[1])), (None, "")) if coordinate else (None, "")
                text = comment["source_text"]
                rows.append({"term_code": term, "request_id": rid, "source_file": path.name,
                             "source_column": "native Excel comment", **comment,
                             "text_matches_student_note": bool(k is not None and normalize(text) in master_notes.get(k, set())),
                             "graduation_topic": bool(GRADUATION.search(text))})
            coverage.append({"term_code": term, "source_kind": kind, "file": path.name, "status": "inspected",
                             "scan_scope": "request_table_columns_context_and_native_comments" if form is not None else "native_excel_comments_only",
                             "staff_or_notes_columns": len(scanned_columns), "nonempty_column_cells": annotations,
                             "native_comment_records": len(comments)})
    columns = ["term_code", "request_id", "source_file", "source_sheet", "source_cell", "source_column", "source_kind",
               "comment_author", "comment_recorded_at", "text_matches_student_note", "graduation_topic", "source_text"]
    comments = pd.DataFrame(rows, columns=columns)
    candidates = comments.loc[comments.graduation_topic.eq(True)].copy()
    candidate_column_rows = candidates.loc[candidates.source_kind.eq("staff_column_candidate_authorship_unverified")]
    if any(sha256(path) != digest for path, digest in hashes.items()):
        raise ValueError("Original source changed while inspecting comments.")
    out.mkdir(parents=True)
    comments.to_csv(out / "all_comments.csv", index=False)
    candidates.to_csv(out / "graduation_candidates.csv", index=False)
    pd.DataFrame(coverage).to_csv(out / "coverage.csv", index=False)
    lines = ["# Department-comment review: graduation status", "",
             "Original 34 inputs, decision labels and graduation labels are unchanged. No model trained or scored.", "",
             f"Original workbooks inspected: {len(seen)}.",
             f"Nonempty note/extra-column cells plus native comment records: {len(comments)} (copies included).",
             f"Graduation-topic candidate cells/comments: {len(candidates)}.",
             f"Graduation hits in extra/staff columns without an exact matching student note: {len(candidate_column_rows)}.", "",
             "These counts are source cells/comments, not independent students or verified graduation statuses.", "",
             "Request workbooks: inspect every non-form column, including extra/unnamed columns and non-master Notes; also retain graduation-topic text in non-identity form fields and unstructured sheets.",
             "All available configured development workbooks: inspect native Excel notes and threaded comments via their XML relationships.",
             "Copy detection compares text to canonical master Notes for matching request metadata. Authorship remains unverified; a header, copy mismatch or comment author alone does not prove department verification.",
             "A statement in a resolution comment may describe the department's eventual action or information recorded later. Preserve the recorded date where supplied; do not automatically backfill this as a pre-decision input.", "",
             "## Next source review", "",
             "Open graduation_candidates.csv. Inspect the exact text, original sheet/cell, copy marker, author/time and request match. Do not convert keyword hits directly into yes/no labels.",
             "All comments are retained in all_comments.csv so abbreviations/wording missed by the topic filter can be reviewed.",
             "The script never infers graduation from E4, FYP, assigned sections, approval or future outcomes.",
             "202710 and live 202720 sources were not inspected. Missing original 202520 files and coverage warnings are recorded in coverage.csv and manifest.json.", "",
             "## Coverage warnings", ""]
    lines += [f"- {item['file']}: {item['warning']}" for item in warnings] or ["- No unparsed comment-part warnings."]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    receipt = {"feature": "graduating_this_term", "label_changes": False, "training_performed": False,
               "source_sha256_before": hashes, "source_sha256_after": {path: sha256(path) for path in hashes},
               "coverage": coverage, "warnings": warnings,
               "counts": {"all_comment_records": len(comments), "graduation_candidates": len(candidates),
                          "extra_column_graduation_candidates_not_matching_student_notes": len(candidate_column_rows)},
               "output_sha256": {name: sha256(out / name) for name in
                                 ("all_comments.csv", "graduation_candidates.csv", "coverage.csv", "report.md")}}
    if receipt["source_sha256_before"] != receipt["source_sha256_after"]:
        raise ValueError("Source changed before finalizing the comment review.")
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Workbooks: {len(seen)} | All source comments/cells: {len(comments)} | Graduation candidates: {len(candidates)}")
    print(f"Coverage warnings: {len(warnings)}")
    print(f"Graduation candidate file: {out / 'graduation_candidates.csv'}")
    print(f"Report: {out / 'report.md'}")
    print("No labels changed; original 34 unchanged; no training performed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-run", type=Path, default=MODEL / "outputs/checklist_retraining/20261120_frozen_main_tree")
    parser.add_argument("--raw-root", type=Path, default=Path(r"C:\Users\user\Downloads\EECE 490"))
    parser.add_argument("--out", type=Path, default=WORK / "outputs/02_department_comments_review")
    args = parser.parse_args()
    inspect(args.source_run.resolve(), args.raw_root.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()

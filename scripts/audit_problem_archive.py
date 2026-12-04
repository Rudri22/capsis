"""Count source form responses across terms without publishing student records.

This audits an authorized local department archive, not model accuracy or staff
labor. Repeated course-specific worksheet copies are deduplicated by form ID
inside each source workbook. Course/lab forms remain separate source streams.
"""

import argparse
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

import openpyxl


def audit(archive_path):
    terms, files, case = {}, [], None
    with zipfile.ZipFile(archive_path) as archive:
        names = sorted(name for name in archive.namelist()
                       if name.lower().endswith(".xlsx") and "registration" in name.lower()
                       and re.match(r"\d{6}/", name))
        for name in names:
            term = name.split("/")[0]
            raw = archive.read(name)
            book = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            responses, occurrences = {}, 0
            inspected_sheets = []
            try:
                for sheet in book.worksheets:
                    rows = sheet.iter_rows(values_only=True)
                    headers = [str(v).strip().lower() for v in next(rows, ())]
                    if not {"id", "id number", "course no."} <= set(headers):
                        continue
                    inspected_sheets.append(sheet.title)
                    for values in rows:
                        row = dict(zip(headers, values))
                        response_id, student = row.get("id"), row.get("id number")
                        if response_id is None or student is None:
                            continue
                        occurrences += 1
                        responses.setdefault(str(response_id).strip(), row)
            finally:
                book.close()
            group = terms.setdefault(term, {"students": set(), "source_form_responses": 0,
                                            "responses_with_completion_time": 0})
            group["source_form_responses"] += len(responses)
            group["students"].update(str(row["id number"]).strip() for row in responses.values())
            group["responses_with_completion_time"] += sum(
                row.get("completion time") is not None for row in responses.values())
            files.append({"archive_member": name,
                          "sha256": hashlib.sha256(raw).hexdigest(),
                          "inspected_form_sheets": inspected_sheets,
                          "unique_response_ids": len(responses),
                          "worksheet_row_occurrences": occurrences,
                          "duplicate_response_occurrences_not_recounted":
                          occurrences - len(responses)})
            if term == "202710" and case is None:
                for reference, row in sorted(responses.items()):
                    course = str(row.get("course no.", "")).strip().upper()
                    if re.search(r"\b490\b", course):
                        case = {
                            "alias": "SOURCE-FALL490-01", "term": term, "course": "EECE 490",
                            "selection": "First source file in sorted archive order, then first "
                                         "sorted form ID for EECE 490; no model result used.",
                            "source_file_sha256": hashlib.sha256(raw).hexdigest(),
                            "requested_crn_recorded": row.get("crn") is not None,
                            "submission_completion_recorded": row.get("completion time") is not None,
                            "restriction_error_recorded": row.get("type of restriction error")
                            is not None,
                            "academic_profile_recorded": row.get("major") is not None
                            and row.get("class") is not None,
                            "scope": "Source request existence and available input fields. "
                                     "No staff action, decision duration or correct outcome inferred.",
                        }
                        break
    if not files or not any(values["source_form_responses"] for values in terms.values()):
        raise ValueError("No source form responses matched the documented archive schema.")
    return {"archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
            "method": "All matching registration workbooks; union of nonempty form IDs across "
                      "worksheets within each workbook. Source IDs and student data stay private.",
            "terms": {term: {**{k: v for k, v in values.items() if k != "students"},
                             "distinct_recorded_student_ids": len(values["students"])}
                      for term, values in sorted(terms.items())},
            "source_files": files, "representative_request": case,
            "limits": ["Source responses are not the cleaned analytical request cohort.",
                       "One form can mention multiple courses; no model request counts inferred.",
                       "This measures recurring recorded workload, not active labor or time saved.",
                       "Names, IDs, contact details, notes and raw response rows are not exported.",
                       "Department testimony about turnaround remains team-relayed."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Choose a new aggregate report path.")
    report = audit(args.archive)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"terms": report["terms"], "source_files": len(report["source_files"]),
                      "representative_case_found": report["representative_request"] is not None},
                     indent=2))


if __name__ == "__main__":
    main()

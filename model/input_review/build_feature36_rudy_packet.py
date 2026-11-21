"""Package the saved cohort and masked comment sources for Rudy; no scan or training."""

import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

WORK = Path(__file__).resolve().parent
FEATURE = "course_needed_to_graduate_on_time"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("CSV headers must be unique")
        rows = list(reader)
        if any(None in row or None in row.values() for row in rows):
            raise ValueError("Malformed CSV row")
        return reader.fieldnames, rows


def write(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def mask(text):
    transformations = []
    substitutions = (
        (r"(?i)(\bmy name is\s+)[^,.;\n]+", r"\1[STUDENT_NAME]", "student_name"),
        (r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[EMAIL]", "email"),
        (r"(?<!\w)\+?\d(?:[\s().-]*\d){7,}(?!\w)", "[DIRECT_IDENTIFIER]", "long_identifier"),
        (r"\b(?i:professor|prof|dr|ms|mrs)(?:\.\s*|\s+)[A-Z][a-zA-Z-]*(?:\s+[A-Z][a-zA-Z-]*){0,2}\b",
         "[FACULTY_OR_STAFF_NAME]", "named_faculty_or_staff"),
        (r"(?i)my father was in the hospital for two months", "[PERSONAL_CIRCUMSTANCE_REDACTED]",
         "unneeded_family_health_detail"),
    )
    for pattern, replacement, tag in substitutions:
        changed = []

        def substitute(match, tag=tag, replacement=replacement, changed=changed):
            if tag == "long_identifier" and re.fullmatch(
                r"(?:19|20)\d{2}\s*[-/]\s*(?:19|20)\d{2}", match[0]
            ):
                return match[0]  # Preserve graduation academic-year evidence.
            changed.append(True)
            return match.expand(replacement)

        text = re.sub(pattern, substitute, text)
        if changed:
            transformations.append(tag)
    return text, ";".join(transformations)


def package(source, run, out):
    if out.exists():
        raise ValueError(f"Packet already exists: {out}; no overwrite")
    required = [source / "working_data.csv", source / "manifest.json", run / "manifest.json",
                run / "request_comment_review.csv", run / "comment_evidence.csv",
                run / "source_scan/manifest.json", run / "source_scan/coverage.csv"]
    before = {str(path): digest(path) for path in required}
    baseline_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    scan_manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if digest(source / "working_data.csv") != baseline_manifest["output_sha256"]["working_data.csv"]:
        raise ValueError("Original 35-input cohort changed")
    for name in ("request_comment_review.csv", "comment_evidence.csv"):
        if digest(run / name) != scan_manifest["output_sha256"][name]:
            raise ValueError("Saved review does not match its manifest")
    raw_scan = json.loads((run / "source_scan/manifest.json").read_text(encoding="utf-8"))
    if digest(run / "source_scan/coverage.csv") != raw_scan["output_sha256"]["coverage.csv"]:
        raise ValueError("Source coverage does not match its manifest")
    _, cohort = read(source / "working_data.csv")
    _, reviews = read(run / "request_comment_review.csv")
    _, evidence = read(run / "comment_evidence.csv")
    ids = [row["request_id"] for row in cohort]
    if len(ids) != 930 or len(set(ids)) != 930 or ids != [row["request_id"] for row in reviews]:
        raise ValueError("Expected the same 930 unique requests in original order")
    if {row["term_code"] for row in cohort} != {"202520", "202610", "202620"}:
        raise ValueError("Unexpected development cohort")
    by_id = {row["request_id"]: row for row in cohort}
    for row in reviews:
        if any(row[key] != by_id[row["request_id"]][key] for key in ("student", "term_code", "course")):
            raise ValueError("Saved review identity differs from baseline")
    excerpts, index = [], []
    linked, notes = defaultdict(list), defaultdict(list)
    evidence_ids, redactions = set(), Counter()
    for row in evidence:
        request_id = row["request_id"]
        if not request_id:
            continue
        if request_id not in by_id or row["term_code"] != by_id[request_id]["term_code"]:
            raise ValueError("Comment identity outside the original cohort")
        evidence_id = row["evidence_id"]
        if not evidence_id or evidence_id in evidence_ids:
            raise ValueError("Duplicate or missing evidence ID")
        evidence_ids.add(evidence_id)
        original_note = row["source_kind"] == "student_master_notes"
        reference = {key: row[key] for key in
                     ("evidence_id", "request_id", "term_code", "source_file", "source_sheet",
                      "source_cell", "source_column", "source_kind")}
        index.append({**reference, "excerpt_included": "yes" if original_note else "no",
                      "withheld_reason": "" if original_note else
                      "copy_or_staff_annotation_text_withheld_to_avoid_outcome_exposure"})
        linked[request_id].append(evidence_id)
        if original_note:
            text, tags = mask(row["source_text"])
            redactions.update(tag for tag in tags.split(";") if tag)
            excerpts.append({**reference, "source_text_masked": text, "redactions": tags,
                             "historical_availability": "not_independently_verified"})
            notes[request_id].append(evidence_id)
    worklist, cutoffs = [], []
    for row in cohort:
        request_id = row["request_id"]
        identity = {key: row[key] for key in ("request_id", "student", "term_code", "course")}
        fields = dict(recorded_major=row["major"], recorded_class_level=row["class_level"],
                      original_student_note_ids=";".join(notes.get(request_id, [])),
                      source_index_ids=";".join(linked.get(request_id, [])),
                      original_student_note_count=len(notes.get(request_id, [])),
                      linked_source_cell_count=len(linked.get(request_id, [])))
        blanks = {key: "" for key in (FEATURE, "source_evidence_ids", "source_reference",
                  "source_quote", "labeling_reason", "reviewer_id", "reviewed_at",
                  "historical_outcome_seen", "source_available_at", "prediction_cutoff",
                  "cutoff_reference", "cutoff_verified_by", "evidence_gaps")}
        worklist.append({**identity, **fields, **blanks, "review_status": "pending"})
        cutoffs.append({**identity, "prediction_cutoff": "", "cutoff_reference": "",
                        "cutoff_verified_by": ""})
    if before != {str(path): digest(path) for path in required}:
        raise ValueError("Source changed during packet preparation")
    out.mkdir(parents=True)
    write(out / "request_worklist.csv", list(worklist[0]), worklist)
    excerpt_fields = ["evidence_id", "request_id", "term_code", "source_file", "source_sheet",
                      "source_cell", "source_column", "source_kind", "source_text_masked",
                      "redactions", "historical_availability"]
    write(out / "source_excerpts.csv", excerpt_fields, excerpts)
    write(out / "source_index.csv", list(index[0]), index)
    write(out / "independent_cutoff_template.csv", list(cutoffs[0]), cutoffs)
    coverage_fields, coverage = read(run / "source_scan/coverage.csv")
    write(out / "source_coverage.csv", coverage_fields, coverage)
    for name, fields in (("request_worklist.csv", list(worklist[0])),
                         ("source_excerpts.csv", excerpt_fields), ("source_index.csv", list(index[0]))):
        if {"decision", "label_flagged", "comment_claim_value", "comment_rule_reason"} & set(fields):
            raise ValueError(f"Outcome or suggestion column leaked into {name}")
    _, emitted = read(out / "request_worklist.csv")
    if emitted != [{key: str(value) for key, value in row.items()} for row in worklist]:
        raise ValueError("Packet changed decoded field values")
    if any(row[FEATURE] or row["review_status"] != "pending" for row in emitted):
        raise ValueError("Reviewer answers must remain blank and pending")
    receipt = {
        "status": "blank_department_review_packet_not_training_data", "requests": len(worklist),
        "requests_by_term": dict(Counter(row["term_code"] for row in cohort)),
        "student_note_excerpts": len(excerpts), "requests_with_original_note": len(notes),
        "linked_source_index_rows": len(index), "requests_with_linked_source_cells": len(linked),
        "requests_without_linked_source_cells": len(worklist) - len(linked),
        "withheld_annotation_or_copy_text_rows": len(index) - len(excerpts),
        "redactions_by_kind": dict(redactions),
        "source_run": "06_graduation_need_comment_labels (executed v1; no suggestions included)",
        "authorization": "Karen explicitly requested giving Rudy everything needed to complete feature 36 labeling, 2026-11-21",
        "sharing_scope": "Masked outcome-free packet in private PR 60; no raw archives or identity vault",
        "pilot_answers_included": False, "automatic_suggestions_included": False,
        "original_outcome_columns_included": False, "training_performed": False,
        "verified_historical_cutoffs": 0, "reviewer_answers_populated": 0,
        "source_sha256": {
            "original35_working_data.csv": digest(source / "working_data.csv"),
            "original35_manifest.json": digest(source / "manifest.json"),
            "comment_review_manifest.json": digest(run / "manifest.json"),
            "comment_evidence.csv": digest(run / "comment_evidence.csv"),
            "raw_scan_manifest.json": digest(run / "source_scan/manifest.json"),
        },
        "raw_workbook_sha256": {Path(path).name: value for path, value in
                                 raw_scan["source_sha256_before"].items()
                                 if Path(path).suffix.lower() == ".xlsx"},
        "sources_unchanged": before == {str(path): digest(path) for path in required},
        "output_sha256": {path.name: digest(path) for path in sorted(out.glob("*.csv"))},
    }
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(json.dumps({key: receipt[key] for key in ("requests", "student_note_excerpts",
                     "requests_with_original_note", "linked_source_index_rows",
                     "requests_without_linked_source_cells", "redactions_by_kind")}, indent=2))
    print(f"Packet: {out}")
    print("Saved-export packaging only; no source rescan, labels or training performed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path,
                        default=WORK / "outputs/02_graduation_year_with_baseline")
    parser.add_argument("--run", type=Path, default=WORK / "outputs/06_graduation_need_comment_labels")
    parser.add_argument("--out", type=Path, default=WORK / "department_feature36_review")
    args = parser.parse_args()
    package(args.source.resolve(), args.run.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()

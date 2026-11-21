"""Build a blank feature-37 review from the already shared packet; no labeling or training."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

WORK = Path(__file__).resolve().parent
FEATURE = "elective_supports_student_focus_area"
CONTEXT = (
    "request_id", "student", "term_code", "course", "recorded_major", "recorded_class_level",
    "original_student_note_ids", "source_index_ids", "original_student_note_count",
    "linked_source_cell_count",
)
REVIEW = (
    "requested_course_role", "course_role_reference", "personal_focus_area_at_request",
    "focus_declaration_status", "focus_source_evidence_ids", "focus_source_reference",
    "focus_source_quote", "course_focus_match_basis", "course_focus_reference",
    "course_focus_quote", FEATURE, "labeling_reason", "applicability",
    "reviewer_id", "reviewed_at", "historical_outcome_seen", "source_available_at",
    "prediction_cutoff", "cutoff_reference", "cutoff_verified_by", "evidence_gaps",
)


def build_review_rows(rows):
    """Copy only allowed context, discarding all older answers and outcome fields."""
    result, seen = [], set()
    for row in rows:
        if not set(CONTEXT) <= set(row):
            raise ValueError("Shared worklist context is incomplete")
        request_id = row["request_id"]
        if not request_id or request_id in seen:
            raise ValueError("Duplicate or blank request identity")
        if row["term_code"] not in {"202520", "202610", "202620"}:
            raise ValueError("Review contains a protected or unsupported term")
        if any(not row[field] for field in ("student", "course")):
            raise ValueError("Review identity is incomplete")
        seen.add(request_id)
        result.append({**{key: row[key] for key in CONTEXT},
                       **{key: "" for key in REVIEW}, "review_status": "pending"})
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(packet, out):
    if out.exists():
        raise ValueError(f"Output already exists: {out}; nothing overwritten")
    manifest_path = packet / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_files = {
        "request_worklist.csv", "source_excerpts.csv", "source_index.csv",
        "source_coverage.csv", "independent_cutoff_template.csv",
    }
    if set(manifest["output_sha256"]) != expected_files:
        raise ValueError("Expected the already-shared five-file source packet")
    before = {name: digest(packet / name) for name in expected_files}
    if before != manifest["output_sha256"]:
        raise ValueError("Source packet differs from its recorded hashes")
    with (packet / "request_worklist.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if len(set(reader.fieldnames or [])) != len(reader.fieldnames or []):
            raise ValueError("Duplicate worklist headers")
        rows = list(reader)
        if any(None in row or None in row.values() for row in rows):
            raise ValueError("Malformed worklist row")
    reviews = build_review_rows(rows)
    if len(reviews) != manifest["requests"] or len(reviews) != 930:
        raise ValueError("Expected the same 930 development requests")
    if before != {name: digest(packet / name) for name in expected_files}:
        raise ValueError("Source packet changed during preparation")
    out.mkdir(parents=True)
    path = out / "feature37_rudy_review.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*CONTEXT, *REVIEW, "review_status"],
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(reviews)
    with path.open(encoding="utf-8", newline="") as handle:
        if list(csv.DictReader(handle)) != reviews:
            raise ValueError("Review context changed during serialization")
    receipt = {
        "feature": FEATURE, "status": "blank_feature37_review_not_training_data",
        "requests": len(reviews), "answers_prefilled": 0, "training_performed": False,
        "source_packet": str(packet), "source_manifest_sha256": digest(manifest_path),
        "source_files_sha256": before,
        "source_excerpts": str(packet / "source_excerpts.csv"),
        "source_index": str(packet / "source_index.csv"),
        "source_coverage": str(packet / "source_coverage.csv"),
        "output_sha256": {path.name: digest(path)},
    }
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Feature 37 review: {path}")
    print("930 blank/pending requests; shared source excerpts reused; no labels or training generated.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, default=WORK / "department_feature36_review")
    parser.add_argument("--out", type=Path, default=WORK / "outputs/09_feature37_focus_review")
    args = parser.parse_args()
    prepare(args.packet.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()

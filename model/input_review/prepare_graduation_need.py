"""Prepare proposed input 36 beside the existing 35; never fit or score a model."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import pandas as pd

WORK = Path(__file__).resolve().parent
MODEL = WORK.parent
sys.path.insert(0, str(MODEL))

from capsis_model.checklist_inputs import sha256  # noqa: E402
from capsis_model.data import DEV_TERMS  # noqa: E402
from capsis_model.graduation_need import (  # noqa: E402
    FEATURE,
    append_graduation_need,
    cutoff_template,
    evidence_selection_coverage,
    graduation_need_template,
)
from capsis_model.trees import ORDER  # noqa: E402

META = ["student", "term_code", "course", "label_flagged", "decision"]


def read_csv_text(path):
    """Read every CSV cell as text before pandas can infer numeric identities."""
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle, strict=True))
    if (not rows or not rows[0] or len(set(rows[0])) != len(rows[0])
            or any(not name for name in rows[0])
            or any(len(row) != len(rows[0]) for row in rows[1:])):
        raise ValueError("CSV needs unique named columns and complete, rectangular rows")
    return pd.DataFrame(rows[1:], columns=rows[0], dtype=str), rows


def prepare(source_dir, out, evidence=None, setup_path=None, cutoffs=None, cutoffs_sha256=None):
    if out.exists():
        raise ValueError(f"Output already exists: {out}; no files overwritten")
    setup_path = setup_path or WORK / "training_setup.json"
    paths = [source_dir / name for name in ("manifest.json", "schema.json", "working_data.csv")]
    paths += [setup_path, Path(__file__).resolve(), MODEL / "capsis_model/graduation_need.py",
              MODEL / "capsis_model/checklist_inputs.py"]
    if evidence is not None:
        paths.append(evidence)
    if (cutoffs is None) != (cutoffs_sha256 is None):
        raise ValueError("Supply independent cutoffs and their previously frozen SHA-256 together")
    if cutoffs is not None:
        if evidence is not None and cutoffs.resolve() == evidence.resolve():
            raise ValueError("Cutoffs must be a separate frozen artifact, not the evidence CSV")
        if (not re.fullmatch(r"[0-9a-fA-F]{64}", cutoffs_sha256)
                or sha256(cutoffs) != cutoffs_sha256.lower()):
            raise ValueError("Independent cutoff file does not match its frozen SHA-256")
        paths.append(cutoffs)
    before = {str(path): sha256(path) for path in paths}
    if cutoffs is not None and before[str(cutoffs)] != cutoffs_sha256.lower():
        raise ValueError("Independent cutoff file changed after its frozen hash was checked")
    manifest = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    schema = json.loads((source_dir / "schema.json").read_text(encoding="utf-8"))
    setup = json.loads(setup_path.read_text(encoding="utf-8"))
    for name in ("schema.json", "working_data.csv"):
        if sha256(source_dir / name) != manifest["output_sha256"][name]:
            raise ValueError("Saved 35-input source changed; reconcile before appending")
    previous = schema["input_columns"]
    inputs = previous + [FEATURE]
    if (schema["input_count"] != 35 or len(set(previous)) != 35
            or FEATURE in previous or set(previous) & (set(META) | {"request_id"})
            or schema["target_column"] != "decision"
            or inputs != setup["input_columns"] or setup["input_count"] != 36):
        raise ValueError("Expected the frozen 35-input table and the proposed 36-input setup")
    text, original_rows = read_csv_text(source_dir / "working_data.csv")
    table = text.set_index("request_id")
    if (len(table) != 930 or table.student.nunique() != 470 or table.student.eq("").any()
            or not pd.to_numeric(table.term_code, errors="coerce").isin(DEV_TERMS).all()
            or not table.decision.isin(ORDER).all()
            or set(table.columns) != set(META + previous)):
        raise ValueError("Source cohort, schema or targets differ from the recorded 35-input export")
    records = read_csv_text(evidence)[0] if evidence is not None else None
    cutoff_records = read_csv_text(cutoffs)[0] if cutoffs is not None else None
    result, coverage = append_graduation_need(table, records, cutoffs=cutoff_records)
    pd.testing.assert_frame_equal(result[table.columns], table)
    template = graduation_need_template(table, cutoff_records)
    cutoff_review = cutoff_template(table)
    selection = evidence_selection_coverage(result, records)
    if before != {str(path): sha256(path) for path in paths}:
        raise ValueError("Source changed while preparing the new feature")
    out.mkdir(parents=True)
    # Write the original decoded cells directly, not a re-serialized inferred
    # dataframe. Preserve source column order and every original field value.
    values = ["" if pd.isna(value) else str(int(value)) for value in result[FEATURE]]
    with (out / "working_data.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(original_rows[0] + [FEATURE])
        writer.writerows(row + [value] for row, value in zip(original_rows[1:], values, strict=True))
    _, emitted_rows = read_csv_text(out / "working_data.csv")
    if [row[:-1] for row in emitted_rows] != original_rows:
        raise ValueError("Original CSV field values changed at the serialization boundary")
    template.to_csv(out / "graduation_need_evidence_template.csv", index=False)
    cutoff_review.to_csv(out / "independent_cutoff_template.csv", index=False)
    for name, breakdown in selection.items():
        breakdown.to_csv(out / f"coverage_{name}.csv", index=False)
    next_schema = {"input_columns": inputs, "input_count": 36, "target_column": "decision",
                   "metadata_columns": ["request_id", "student", "term_code", "course", "label_flagged"],
                   "status": "proposed_feature36_pending_review_and_evidence",
                   "new_field": {"name": FEATURE, "coverage": coverage}}
    (out / "schema.json").write_text(json.dumps(next_schema, indent=2), encoding="utf-8")
    report = ["# Proposed feature 36: course needed to graduate on time", "",
              "Original 35 input values, request order, metadata and decision targets are unchanged.",
              f"Requests: {len(result)}. Proposed inputs: 36. New-field coverage: {coverage}.", "",
              "1 = source establishes the requested course is needed this term to avoid graduation delay.",
              "0 = source explicitly establishes no such graduation timing need. Blank = unknown.",
              "A compulsory course, E4 standing or focus-area preference alone supplies neither answer.",
              "Optional electives supporting a personal focus area remain a separate preference.",
              "Without an evidence CSV, all 930 new values remain unknown; adding the name does not supply data.",
              "Fill and review independent_cutoff_template.csv separately, freeze its SHA-256 before evidence ingestion, and supply --cutoffs FILE --cutoffs-sha256 HASH.",
              "Complete the private evidence template from genuine archived request-time records; supply --evidence FILE and a new output directory.",
              "Evidence must match the independently frozen request cutoff instant/reference. Requests without an established cutoff remain unknown.",
              "Cutoff identity, references, verifier, explicit timezone, frozen hash and broad historical term/year bounds are checked. No historical dates are invented.",
              "These checks cannot authenticate the underlying records or archive references; those still require department review.",
              "coverage_by_term.csv and coverage_by_term_and_outcome.csv report submitted/accepted values, yes/no/unknown counts and selection/coverage rates. Outcomes are diagnostics only, never inputs to feature labeling.",
              "Original CSV cell text (including identifiers, blanks, numeric spelling and labels) was checked before pandas inference and after serialization; CSV quoting/line-ending bytes may differ.",
              "No source labels, allocator, training settings or live semester data changed. No model fitted or scored.",
              "An input may help a classifier learn recorded decision patterns; it cannot guarantee graduation-first allocation.",
              "Rudy's review and supported coverage are still needed before any development comparison.", ""]
    (out / "report.md").write_text("\n".join(report), encoding="utf-8")
    receipt = {"inputs": inputs, "input_count": 36, "coverage": coverage,
               "status": next_schema["status"], "training_performed": False,
               "original_35_values_preserved": True, "original_targets_preserved": True,
               "original_csv_cells_preserved": True,
               "independent_cutoffs_sha256": cutoffs_sha256.lower() if cutoffs_sha256 else None,
               "selection_coverage": {name: value.to_dict(orient="records") for name, value in selection.items()},
               "source_sha256_before": before,
               "source_sha256_after": {str(path): sha256(path) for path in paths},
               "output_sha256": {name: sha256(out / name) for name in
                                 ("working_data.csv", "schema.json", "report.md", "graduation_need_evidence_template.csv",
                                  "independent_cutoff_template.csv", "coverage_by_term.csv", "coverage_by_term_and_outcome.csv")}}
    if receipt["source_sha256_before"] != receipt["source_sha256_after"]:
        raise ValueError("Source changed before finalizing the proposed feature")
    (out / "manifest.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    print(f"Feature 36: {FEATURE} | {coverage}")
    print(f"Combined review file: {out / 'working_data.csv'}")
    print(f"Report: {out / 'report.md'}")
    print("Proposed 36-input review only; original 35 and targets preserved; no training performed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=WORK / "outputs/02_graduation_year_with_baseline")
    parser.add_argument("--out", type=Path, default=WORK / "outputs/03_graduation_need_proposal")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--cutoffs", type=Path, help="Separately reviewed/frozen request-cutoff CSV")
    parser.add_argument("--cutoffs-sha256", help="Previously recorded SHA-256 of that independent cutoff CSV")
    args = parser.parse_args()
    prepare(args.source_dir.resolve(), args.out.resolve(), args.evidence.resolve() if args.evidence else None,
            cutoffs=args.cutoffs.resolve() if args.cutoffs else None, cutoffs_sha256=args.cutoffs_sha256)


if __name__ == "__main__":
    main()

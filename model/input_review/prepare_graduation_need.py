"""Prepare proposed input 36 beside the existing 35; never fit or score a model."""

import argparse
import json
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
    graduation_need_template,
)
from capsis_model.trees import ORDER  # noqa: E402

META = ["student", "term_code", "course", "label_flagged", "decision"]


def prepare(source_dir, out, evidence=None, setup_path=None):
    if out.exists():
        raise ValueError(f"Output already exists: {out}; no files overwritten")
    setup_path = setup_path or WORK / "training_setup.json"
    paths = [source_dir / name for name in ("manifest.json", "schema.json", "working_data.csv")]
    paths += [setup_path, Path(__file__).resolve(), MODEL / "capsis_model/graduation_need.py",
              MODEL / "capsis_model/checklist_inputs.py"]
    if evidence is not None:
        paths.append(evidence)
    before = {str(path): sha256(path) for path in paths}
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
    table = pd.read_csv(source_dir / "working_data.csv", keep_default_na=False).set_index("request_id")
    if (len(table) != 930 or table.student.nunique() != 470 or table.student.eq("").any()
            or not table.term_code.isin(DEV_TERMS).all()
            or not table.decision.isin(ORDER).all()
            or set(table.columns) != set(META + previous)):
        raise ValueError("Source cohort, schema or targets differ from the recorded 35-input export")
    records = pd.read_csv(evidence, keep_default_na=False) if evidence is not None else None
    result, coverage = append_graduation_need(table, records)
    result = result[META + inputs]
    pd.testing.assert_frame_equal(result[table.columns], table)
    template = graduation_need_template(table)
    if before != {str(path): sha256(path) for path in paths}:
        raise ValueError("Source changed while preparing the new feature")
    out.mkdir(parents=True)
    result.to_csv(out / "working_data.csv", index_label="request_id")
    template.to_csv(out / "graduation_need_evidence_template.csv", index=False)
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
              "Complete the private evidence template with genuine archived request-time records and rerun to a new output directory with --evidence FILE.",
              "The validator checks recorded identities, references and time ordering; it does not authenticate records or historical cutoff claims.",
              "No source labels, allocator, training settings or live semester data changed. No model fitted or scored.",
              "An input may help a classifier learn recorded decision patterns; it cannot guarantee graduation-first allocation.",
              "Rudy's review and supported coverage are still needed before any development comparison.", ""]
    (out / "report.md").write_text("\n".join(report), encoding="utf-8")
    receipt = {"inputs": inputs, "input_count": 36, "coverage": coverage,
               "status": next_schema["status"], "training_performed": False,
               "original_35_values_preserved": True, "original_targets_preserved": True,
               "source_sha256_before": before,
               "source_sha256_after": {str(path): sha256(path) for path in paths},
               "output_sha256": {name: sha256(out / name) for name in
                                 ("working_data.csv", "schema.json", "report.md", "graduation_need_evidence_template.csv")}}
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
    args = parser.parse_args()
    prepare(args.source_dir.resolve(), args.out.resolve(), args.evidence.resolve() if args.evidence else None)


if __name__ == "__main__":
    main()

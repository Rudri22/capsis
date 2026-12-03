"""Trace aggregate target-label interpretation from a trusted PR70 preparation."""

import argparse
import hashlib
import importlib
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--targets", type=Path, required=True,
                        help="Trusted locally prepared fall_updated.pkl, not an uploaded file")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("Choose a new output path")
    root, base = args.source.resolve(), args.prepared.resolve()
    sys.path.insert(0, str(root / "model"))
    data = importlib.import_module("capsis_model.data")
    cleaning = importlib.import_module("capsis_model.cleaning")
    frame = pd.read_pickle(args.targets)
    options = pd.read_pickle(base / "features/fall_option_frame.pkl")
    clean = base / "sources/clean"
    def read(path):
        return pd.read_csv(path, dtype=str, keep_default_na=False)

    requests, decisions = read(clean / "requests.csv"), read(clean / "decisions.csv")
    opened = cleaning.opened_after_form(
        decisions, requests, pd.read_csv(base / "sources/resis/sections.csv", low_memory=False),
        pd.read_csv(clean / "overrides.csv", low_memory=False),
    ).set_index("request_id")
    decisions, request_index = decisions.set_index("request_id"), requests.set_index("request_id")
    reasons = Counter()
    for key, row in frame.iterrows():
        original = decisions.loc[key]
        if original.outcome != "placed_alternative":
            continue
        mine = options[options.request_id.astype(str).eq(str(key))]
        listed = mine[~mine.is_new_section_option.astype(bool)]
        if row.decision == "requested section":
            if key in data.TYPED_CRN_FIXES:
                reason = "documented typed CRN correction"
            elif key in data.ANY_SECTION_REQUESTS:
                reason = "documented any-section interpretation"
            elif listed.option_id.nunique() == 1:
                reason = "single listed section inferred as intended"
            elif (str(request_index.loc[key, "staff_added"]).lower() == "true"
                  and not str(request_index.loc[key, "requested_crn_raw"]).strip()):
                reason = "blank staff-entered request interpreted as any-section"
            else:
                reason = "unresolved mapping"
            reasons[reason] += 1
        elif row.decision == "new section":
            reason = ("new-section timing rule reproduced"
                      if opened.loc[key, "outcome"] == "placed_new_section"
                      else "unresolved new-section mapping")
            reasons[reason] += 1
    hashes = {}
    for name in ("data.py", "evaluate.py", "cleaning.py"):
        blob = (root / "model/capsis_model" / name).read_bytes().replace(b"\r\n", b"\n")
        hashes[name] = hashlib.sha256(blob).hexdigest()
    report = {
        "cohort_requests": len(frame), "changed_label_cases": sum(reasons.values()),
        "reproduced_reasons": dict(reasons), "target_definition_source_hashes": hashes,
        "limits": "Interpretation rules are not changes to raw department outcomes or proof "
                  "of academic correctness. Target interpretation differs from feature leakage.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

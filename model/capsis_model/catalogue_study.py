"""Prepare a frozen 34-vs-35 catalogue study; use checklist_retraining to fit it."""

import argparse
import importlib.metadata
import json
from pathlib import Path

import joblib

from .catalogue_context import AVAILABILITY, DEPENDENCY, catalogue_context
from .checklist_inputs import sha256
from .checklist_retraining import assert_hashes, freeze_cohort, source_hashes, write_json
from .features import _catalogue


def prepare(source_run, root, original, raw_root, out, repo):
    import pandas as pd

    previous = json.loads((source_run / "manifest.json").read_text())
    if not (source_run / "completed.json").exists():
        raise ValueError("Catalogue comparison needs a completed, frozen source study")
    if sha256(source_run / "features.joblib") != previous["features_sha256"]:
        raise ValueError("Frozen source feature values changed")
    before = source_hashes(root, original, raw_root, repo)
    before.update(
        {
            str((source_run / name).resolve()): sha256(source_run / name)
            for name in ("manifest.json", "features.joblib", "folds.json", "completed.json")
        }
    )
    # Source data may not drift while the control reuses frozen feature values.
    for path, expected in previous["source_and_code_sha256"].items():
        if not Path(path).is_relative_to(repo) and (
            not Path(path).exists() or sha256(path) != expected
        ):
            raise ValueError(
                "Original private source data changed; reconcile before reusing frozen inputs"
            )
    table = freeze_cohort(
        joblib.load(source_run / "features.joblib"), pd.read_csv(original / "predictions.csv")
    )
    inputs = json.loads((original / "results.json").read_text())["config"]["inputs"]
    if inputs != previous["baseline"] or len(inputs) != 34:
        raise ValueError("The original baseline input list changed")
    rules, programs = _catalogue()
    result = catalogue_context(table, rules, programs)
    if not result[inputs + ["decision", "student", "term_code"]].equals(
        table[inputs + ["decision", "student", "term_code"]]
    ):
        raise ValueError("Catalogue lookup changed frozen inputs or labels")
    assert_hashes(before)
    out.mkdir(parents=True, exist_ok=False)
    joblib.dump(result, out / "features.joblib", compress=3)
    coverage = {
        str(term): {
            c: {
                "positive": int(rows[c].eq(1).sum()),
                "negative": int(rows[c].eq(0).sum()),
                "unknown": int(rows[c].isna().sum()),
            }
            for c in (DEPENDENCY, AVAILABILITY)
        }
        for term, rows in result.groupby("term_code")
    }
    manifest = {
        "schema_version": 2,
        "study_title": "Retrospective catalogue dependency: 34 versus 35 predictors",
        "purpose": "One bounded development comparison; catalogue and inherited schedule timing uncertified",
        "development_terms": previous["development_terms"],
        "excluded_term": 202710,
        "requests": len(result),
        "students": int(result.student.nunique()),
        "original_targets_changed": 0,
        "baseline": inputs,
        "profiles": ["full34", "catalogue35", "availability35"],
        "primary_augmented": "catalogue35",
        "profile_extra_fields": {
            "full34": [],
            "catalogue35": [DEPENDENCY],
            "availability35": [AVAILABILITY],
        },
        "available_extra_fields": [DEPENDENCY],
        "verification": {"accepted_records": 0},
        "coverage": coverage,
        "source_and_code_sha256": before,
        "features_sha256": sha256(out / "features.joblib"),
        "source_run_features_sha256": previous["features_sha256"],
        "versions": {
            package: importlib.metadata.version(package) for package in previous["versions"]
        },
        "fixed_search": previous["fixed_search"],
        "limitations": [
            "2025-26 parsed catalogue only; 202520 context unknown",
            "course/cohort applicability and publication timing uncertified",
            "OR alternatives possible; individual remaining need not established",
            "schedule and capacity features inherit retrospective provenance limitations",
        ],
    }
    write_json(out / "manifest.json", manifest)
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in ("requests", "students", "profiles", "profile_extra_fields", "coverage")
            },
            indent=2,
        ),
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical-research", required=True, action="store_true")
    for name in ("source-run", "root", "original", "raw-root", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    prepare(
        args.source_run.resolve(),
        args.root.resolve(),
        args.original.resolve(),
        args.raw_root.resolve(),
        args.out.resolve(),
        Path(__file__).resolve().parents[2],
    )


if __name__ == "__main__":
    main()

"""Run the predeclared, development-only feature and nested-selection study.

Outputs contain private request-level records and belong in ignored model/outputs.
The baseline is a completed guarded_rerun.py training directory; existing ablations
may be reused only after checksum, source, configuration and split verification.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

MODEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODEL))

from capsis_model.form_features import PROFILES  # noqa: E402
from capsis_model.model_experiment import run_nested  # noqa: E402
from capsis_model.safe_training import run_form_only  # noqa: E402


def verified_manifest(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    before = manifest.get("source_sha256_before", manifest.get("input_sha256_before"))
    after = manifest.get("source_sha256_after", manifest.get("input_sha256_after"))
    if not before or before != after:
        raise ValueError("Recorded source hashes changed or are absent")
    for name, expected in manifest["output_sha256"].items():
        if Path(name).name != name:
            raise ValueError("Output manifest contains a nonlocal filename")
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Output checksum mismatch: {name}")
    return manifest, before


def assert_comparable(baseline, candidate, *, nested=False, filtered_train=False):
    """Compare targets and actual membership, not merely aggregate sample counts."""
    a = pd.read_csv(Path(baseline) / "predictions.csv")
    b = pd.read_csv(Path(candidate) / "predictions.csv")
    keys = ["evaluation", "fold", "request_id"]
    columns = keys + ["student", "term_code", "decision"]
    a = a.sort_values(keys).reset_index(drop=True)
    b = b.sort_values(keys).reset_index(drop=True)
    if not a[columns].equals(b[columns]):
        raise ValueError("Evaluation requests, targets or group identity changed")
    afolds = json.loads((Path(baseline) / "preflight.json").read_text())["folds"]
    bfolds = (
        json.loads((Path(candidate) / "folds.json").read_text())
        if nested
        else json.loads((Path(candidate) / "preflight.json").read_text())["folds"]
    )
    for first, second in zip(afolds, bfolds, strict=True):
        if first["evaluation"] != second["evaluation"] or first["fold"] != second["fold"]:
            raise ValueError("Evaluation fold changed")
        if first["validation_request_ids"] != second["validation_request_ids"]:
            raise ValueError("Validation membership changed")
        if filtered_train:
            if not set(second["train_request_ids"]) <= set(first["train_request_ids"]):
                raise ValueError("Flag sensitivity introduced training requests")
        elif first["train_request_ids"] != second["train_request_ids"]:
            raise ValueError("Training membership changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", required=True)
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--out", required=True, help="Fresh experiment directory")
    parser.add_argument("--reuse-ablation", help="Previously completed four-profile ablations")
    args = parser.parse_args()
    clean, baseline, out = Path(args.clean), Path(args.baseline), Path(args.out)
    if out.exists() or clean.resolve() in out.resolve().parents:
        parser.error("Study output must be fresh and outside source data")
    initial_code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    _, expected = verified_manifest(baseline)
    config = json.loads((baseline / "results.json").read_text())["config"]
    if any(
        config.get(k) != v
        for k, v in dict(
            depths=[2, 3, 4, 5],
            min_samples_leaf=5,
            weighting="none",
            seed=0,
            new_section_bar=0.7,
            quick=False,
            train_without_flagged=False,
            preflight_only=False,
            features=["major", "class_raw", "error_type"],
        ).items()
    ):
        parser.error("Baseline does not match the predeclared guarded configuration")
    for name, digest in expected.items():
        if hashlib.sha256((clean / name).read_bytes()).hexdigest() != digest:
            parser.error("Inputs differ from the frozen baseline")
    ablation = Path(args.reuse_ablation) if args.reuse_ablation else out / "ablation"
    records = []
    for profile in PROFILES:
        destination = ablation / profile
        if args.reuse_ablation:
            manifest, inputs = verified_manifest(destination)
            if inputs != expected:
                raise ValueError("Ablation inputs differ from baseline")
            actual = manifest["configuration"]
            for key, value in config.items():
                if key in ("features", "feature_profile"):
                    continue
                if actual.get(key) != value:
                    raise ValueError(f"Ablation baseline setting changed: {key}")
            if actual["features"] != list(PROFILES[profile]):
                raise ValueError("Ablation features do not match the declared profile")
        else:
            print(f"Feature ablation: {profile}", flush=True)
            run_form_only(
                clean, destination, feature_profile=profile, expected_source_hashes=expected
            )
        assert_comparable(baseline, destination)
        if profile == "form-only":
            pd.testing.assert_frame_equal(
                pd.read_csv(baseline / "predictions.csv"),
                pd.read_csv(destination / "predictions.csv"),
            )
        records.append({"name": profile, "path": str(destination.resolve())})
    print(
        "Baseline reproduced; all four ablations match the frozen cohort and seven splits.",
        flush=True,
    )
    runs = [
        ("nested_seed0", dict(seed=0, references=True)),
        ("nested_seed7", dict(seed=7, references=False)),
        ("nested_seed42", dict(seed=42, references=False)),
        ("nested_unflagged_train", dict(seed=0, references=False, train_without_flagged=True)),
        ("course_transfer", dict(seed=0, references=False, course_transfer=True)),
    ]
    for name, configuration in runs:
        destination = out / name
        print(f"Study stage: {name}", flush=True)
        run_nested(clean, destination, expected_source_hashes=expected, **configuration)
        verified_manifest(destination)
        if configuration["seed"] == 0 and not configuration.get("course_transfer", False):
            assert_comparable(
                baseline,
                destination,
                nested=True,
                filtered_train=configuration.get("train_without_flagged", False),
            )
        records.append({"name": name, "path": str(destination.resolve())})
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != initial_code_hash:
        raise ValueError("Study orchestration code changed during the run")
    index = {
        "baseline": str(baseline.resolve()),
        "source_sha256": expected,
        "runs": records,
        "protocol_sha256": hashlib.sha256((MODEL / "EXPERIMENT_PLAN.md").read_bytes()).hexdigest(),
        "runner_sha256": initial_code_hash,
        "protected_term_scored": False,
        "scope": "development classifier analysis; real allocation comparison pending",
    }
    out.mkdir(exist_ok=True, parents=True)
    (out / "study_index.json").write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print(f"Completed study: {out / 'study_index.json'}", flush=True)


if __name__ == "__main__":
    main()

"""Independently refit the published predictor study from checksum-verified inputs.

This checks category predictions, not the downstream allocation comparison.
Only the exact trusted private pickle files in the published packet manifest
are accepted. Never use this command with arbitrary uploaded pickle content.
"""

import argparse
import csv
import hashlib
import importlib.metadata
import json
import math
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--model-inputs", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    baseline, output = args.baseline.resolve(), args.output.resolve()
    if output.exists():
        raise ValueError("Choose a new private output directory.")
    manifest = json.loads((ROOT / "final/private-reviewer-packet-manifest.json").read_bytes())
    source_hashes = {}
    for name in ("updated/training_updated.pkl", "updated/fall_updated.pkl",
                 "competition/training-competition-features.csv"):
        path = baseline / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != manifest["files_sha256"]["baseline/" + name]:
            raise ValueError("Private input does not match the trusted packet: " + name)
        source_hashes[name] = digest
    artifact_path = ROOT / "web/workflow/model_artifacts/pr70_tree.json"
    artifact = json.loads(artifact_path.read_bytes())
    columns = artifact["input_columns"]
    requests = {}
    with args.model_inputs.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            reference = row["request_id"]
            if reference in requests:
                raise ValueError("Duplicate model input reference.")
            features = {}
            for name in columns:
                value = row[name]
                if name != "major":
                    value = float(value) if value.strip() else None
                    if value is not None and not math.isfinite(value):
                        value = None
                features[name] = value
            requests[reference] = {"features": features}
    if len(requests) != 188:
        raise ValueError("Expected the recorded 188-request model-input cohort.")
    output.mkdir(parents=True)
    paired_path = output / "paired-features.json"
    paired_path.write_text(json.dumps({"requests": requests}, indent=2), encoding="utf-8")
    command = [sys.executable, ROOT / "model/scripts/prepare_predictor_baselines.py",
               "--run", baseline, "--paired-inputs", paired_path, "--artifact", artifact_path,
               "--include-sensitivity", "--output", output / "predictions.json"]
    with (output / "execution.log").open("w", encoding="utf-8") as stream:
        subprocess.run([str(part) for part in command], cwd=ROOT, check=True,
                       stdout=stream, stderr=subprocess.STDOUT)
    actual = json.loads((output / "predictions.json").read_bytes())
    saved = json.loads((ROOT / "final/results/baselines/results.json").read_bytes())
    matches = {}
    for name, expected in saved["predictors"].items():
        if expected["category_correct"] is None:
            continue  # The requested-only handoff rule has no category-accuracy target.
        observed = actual["category_correct"].get(name)
        matches[name] = {"expected": expected["category_correct"], "observed": observed,
                         "matches": observed == expected["category_correct"]}
    if not matches:
        raise ValueError("The reviewed predictor comparison has no checkable category counts.")
    report = {
        "source_hashes": source_hashes,
        "model_input_csv_sha256": hashlib.sha256(args.model_inputs.read_bytes()).hexdigest(),
        "fitted_tree_sha256": artifact["fitted_artifact_sha256"],
        "requests": len(requests), "recorded_predictors_checked": len(matches),
        "category_matches": matches,
        "all_recorded_category_counts_match": all(row["matches"] for row in matches.values()),
        "environment": {"python": platform.python_version(), **{
            name: importlib.metadata.version(name)
            for name in ("numpy", "pandas", "scipy", "scikit-learn")}},
        "runner_sha256_normalized": hashlib.sha256(Path(__file__).read_bytes().replace(
            b"\r\n", b"\n")).hexdigest(),
        "scope": "Independent predictor-level refits and category-count comparison. "
                 "Does not reproduce 158/133/160 allocation outcomes, certify the pinned "
                 "environment, or establish an untouched final-system test.",
    }
    (output / "predictor-receipt.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not report["all_recorded_category_counts_match"]:
        raise ValueError("Predictor counts differ; preserve the recorded discrepancy.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Predictor reproduction did not pass: {exc}. Preserve the logs.") from exc

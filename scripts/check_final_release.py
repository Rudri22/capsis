"""Check that the final release points to the actual selected runtime and results."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check():
    manifest = json.loads((ROOT / "final/manifest.json").read_bytes())
    for name, expected in manifest["files_sha256_normalized"].items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT):
            raise ValueError("Release path escapes the repository")
        digest = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if digest != expected:
            raise ValueError("Final release file changed: " + name)
    fall = json.loads((ROOT / "final/results/fall/results.json").read_bytes())
    current = json.loads((ROOT / "docs/allocation-policy-evidence.json").read_bytes())
    baseline = json.loads((ROOT / "final/results/baselines/results.json").read_bytes())
    artifact = json.loads((ROOT / manifest["model"]["artifact"]).read_bytes())
    if fall != current:
        raise ValueError("Final Fall results differ from the current policy evidence")
    if not (fall["allocation_policy"] == baseline["allocation_policy"]
            == manifest["allocation_policy"] == "tree-classification-preserved-v1"):
        raise ValueError("A superseded allocation policy is selected")
    if (artifact["fitted_artifact_sha256"] != manifest["model"]["fitted_sha256"]
            or len(artifact["input_columns"]) != 10):
        raise ValueError("The final model contract differs from the deployed artifact")
    if baseline["predictors"]["Decision tree + allocator (ours)"]["summary"] != {
            k: v for k, v in fall["summary"]["tree_allocator"].items()
            if k != "observed_build_seconds"}:
        raise ValueError("Baseline comparison does not reproduce the final system")
    control = json.loads((ROOT / "final/results/baselines/requested-only.json").read_bytes())
    name = "Requested-section-only rules (no allocator)"
    if baseline["predictors"].get(name) != control["predictors"][name]:
        raise ValueError("The standalone rule differs from its measured run")
    recipe = control["operational_policy_control"]
    if (recipe["allocator_invocations"] != 0
            or control["predictors"][name]["optimizer_optimal"] is not None):
        raise ValueError("A standalone rule must not claim allocator execution or optimality")
    for path, field in (("web/workflow/requested_only.py", "source_sha256_normalized"),
                        ("docs/requested-only-baseline-protocol.txt", "protocol_sha256_normalized")):
        if hashlib.sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n")).hexdigest() != recipe[field]:
            raise ValueError("The frozen rule/protocol changed after its measured run")
    if {"Capacity rule + allocator", "Three-input learned tree control + allocator",
            "Department-policy rules (no allocator)"} & set(
            baseline["predictors"]):
        raise ValueError("Superseded diagnostic controls are still primary baselines")
    if recipe["allows_unrequested_alternatives"] is not False:
        raise ValueError("The naive requested-only reference cannot search alternatives")
    deterministic = [key for key in baseline["predictors"]
                     if not key.startswith("Training-frequency random")]
    random_runs = len(baseline["predictors"]) - len(deterministic)
    if (len(deterministic) != 7 or random_runs != 20
            or baseline["method_counts"]["main_method_families_including_selected"] != 8):
        raise ValueError("Baseline method families are confused with repeated runs")
    groups = fall["descriptive_group_outcomes"]
    if groups["uncertainty"]["method"] != "within-group student-cluster percentile bootstrap":
        raise ValueError("Subgroup uncertainty does not preserve students")
    for dimension in groups["by"].values():
        for group in dimension["groups"]:
            if (group["department_accepted"] + group["department_rejected"] != group["requests"]
                    or group["offered_by_both"] + group["department_accepted_but_unresolved"]
                    != group["department_accepted"]):
                raise ValueError("Department-paired subgroup counts do not reconcile")
    distribution = json.loads((ROOT / "final/results/fall/section-distribution.json").read_bytes())
    if (sum(r["department"] for rows in distribution.values() for r in rows) != 181
            or sum(r["model"] for rows in distribution.values() for r in rows) != 158):
        raise ValueError("Final section distributions do not match aggregate totals")
    print(json.dumps({"release": manifest["release"], "checks_passed": True,
                      "model_inputs": 10, "supported": 158, "staff_reviews": 30,
                      "baseline_configurations": len(baseline["predictors"])}, indent=2))


if __name__ == "__main__":
    check()

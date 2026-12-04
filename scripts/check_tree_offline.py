"""Rerun the frozen tree on the committed synthetic cases with the Python standard library only.

No Django, Docker, database or private data is needed. The script:
1. checks the release manifest hash of web/workflow/model_artifacts/pr70_tree.json;
2. walks the frozen tree with the same encoding as web/workflow/demo_tree.py
   (float32 split values, one-hot major, missing values follow missing_goes_left);
3. runs the unfitted requested-first capacity rule from model/capsis_model/capacity_rule.py;
4. compares both labels and checks the named split appears on the route with final/results/model-defense-cases.json.

It reproduces the synthetic model-defense cases only. It does not rerun the Fall
comparison, which needs the authorized private packet (see final/OPEN_REVIEW_CHECKS.md).

Usage, from the repository root:
    python scripts/check_tree_offline.py
"""

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "web/workflow/model_artifacts/pr70_tree.json"
CASES = ROOT / "final/results/model-defense-cases.json"
MANIFEST = ROOT / "final/manifest.json"

sys.path.insert(0, str(ROOT / "model"))
from capsis_model.capacity_rule import (
    capacity_rule,
)


def normalized_sha256(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def encoded_value(row, feature, artifact):
    column, separator, category = feature.partition("=")
    value = row[column]
    if separator:
        text = str(value).strip()
        if text in artifact["blank_category_values"]:
            text = artifact["unknown_category"]
        if category == "other":
            return float(
                text != artifact["unknown_category"]
                and text not in artifact["categorical_levels"][column]
            )
        return float(text == category)
    try:
        value = float({"True": 1, "False": 0}.get(value, value))
        return struct.unpack("f", struct.pack("f", value))[0]
    except (TypeError, ValueError, OverflowError):
        return math.nan


def walk(row, artifact):
    index, route = 0, []
    while True:
        node = artifact["nodes"][index]
        if "recommendation" in node:
            return node["recommendation"], route
        value = encoded_value(row, node["feature"], artifact)
        left = node["missing_goes_left"] if math.isnan(value) else value <= node["threshold"]
        route.append(node["feature"])
        index = node["left"] if left else node["right"]


def tree_shape(artifact, index=0, depth=0):
    node = artifact["nodes"][index]
    if "recommendation" in node:
        return depth, 1
    left = tree_shape(artifact, node["left"], depth + 1)
    right = tree_shape(artifact, node["right"], depth + 1)
    return max(left[0], right[0]), left[1] + right[1]


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    hashes = manifest["files_sha256_normalized"]
    artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    fixture = json.loads(CASES.read_text(encoding="utf-8"))
    depth, leaves = tree_shape(artifact)

    checks = {
        "artifact_hash_matches_manifest": normalized_sha256(ARTIFACT) == hashes[ARTIFACT.relative_to(ROOT).as_posix()],
        "fixture_hash_matches_manifest": normalized_sha256(CASES) == hashes[CASES.relative_to(ROOT).as_posix()],
        "fixture_is_synthetic": fixture.get("synthetic") is True,
    }
    results = []
    for case in fixture["cases"]:
        features = fixture["base_features"] | case["changes"]
        assert set(features) == set(artifact["input_columns"]), case["id"]
        tree_label, route = walk(features, artifact)
        rule_label = capacity_rule(features)
        ok = (tree_label == case["expected_tree"]
              and rule_label == case["expected_capacity_rule"]
              and case["decisive_feature"] in route)
        results.append({"case": case["id"], "tree": tree_label, "expected_tree": case["expected_tree"],
                        "capacity_rule": rule_label, "passed": ok})

    checks["all_cases_match"] = bool(results) and all(r["passed"] for r in results)
    report = {
        "scope": "Synthetic model-defense cases only; the Fall comparison needs the private packet.",
        "model": artifact["model_name"],
        "inputs": len(artifact["input_columns"]),
        "tree_depth": depth,
        "tree_leaves": leaves,
        "checks": checks,
        "results": results,
        "all_checks_passed": all(checks.values()),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["all_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())

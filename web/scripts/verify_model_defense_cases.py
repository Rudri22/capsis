"""Verify synthetic examples with the released scorer and capacity comparator."""

import json
import sys
from pathlib import Path

from workflow import demo_tree


def verify():
    root = Path(demo_tree.__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "model"))
    from capsis_model.capacity_rule import capacity_rule

    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    path = root / "final/results/model-defense-cases.json"
    fixture = json.loads(path.read_bytes())
    assert fixture["synthetic"] is True
    results = []
    for case in fixture["cases"]:
        features = fixture["base_features"] | case["changes"]
        assert set(features) == set(artifact["input_columns"])
        route = []
        tree_label = demo_tree.walk(features, artifact, path=route)
        rule_label = capacity_rule(features)
        assert tree_label == case["expected_tree"], case["id"]
        assert rule_label == case["expected_capacity_rule"], case["id"]
        assert case["decisive_feature"] in {node["feature"] for node, _, _ in route}
        results.append({"case": case["id"], "tree": tree_label, "capacity_rule": rule_label})
    return results


print(json.dumps({"all_checks_passed": True, "results": verify()}, indent=2))

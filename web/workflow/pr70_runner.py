"""Run the checksum-pinned PR #70 optimizer in its own import environment."""

import hashlib
import json
import sys
from pathlib import Path


def main():
    vendor = Path(__file__).with_name("pr70_vendor")
    manifest = json.loads((vendor / "manifest.json").read_text())
    for name, expected in manifest.items():
        if not name.endswith(".py"):
            continue
        source = (vendor / name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(source).hexdigest() != expected:
            raise ValueError("The pinned PR70 allocator source changed")
    sys.path.insert(0, str(vendor))
    from joint_stage import Resource, propose

    payload = json.load(sys.stdin)
    resources = {key: Resource(**value) for key, value in payload["resources"].items()}
    result = propose(
        payload["term"], payload["requests"], payload["options"], resources,
        resource_term_code=payload["term"], use_tree_decisions=True,
        allocation_policy="tree-classification-preserved-v1",
    )
    json.dump(result, sys.stdout)


if __name__ == "__main__":
    main()

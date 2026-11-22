"""Restore missing code from the preservation checkout into an extracted private ZIP."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


def restore(code_root, data_root, smoke=False):
    code_root, data_root = code_root.resolve(), data_root.resolve()
    manifest = json.loads((data_root / "FREEZE_MANIFEST.json").read_text())
    copies = []
    for name, record in manifest["files"].items():
        parts = Path(name).parts
        if parts[0] not in {"project", "archive_tools"}:
            continue
        relative = Path(*parts[1:]) if parts[0] == "project" else Path(name)
        source, target = (code_root / relative).resolve(), (data_root / name).resolve()
        if not source.is_relative_to(code_root) or not target.is_relative_to(data_root):
            raise ValueError("Unsafe restoration path")
        if hashlib.sha256(source.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("Preserved code differs from backup: " + name)
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("Destination contains conflicting code: " + name)
        copies.append((source, target))
    for source, target in copies:
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    command = [sys.executable, str(data_root / "archive_tools/verify_original34_freeze.py"),
               "--root", str(data_root)]
    if smoke:
        command.append("--smoke")
    subprocess.run(command, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code-root", required=True, type=Path)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    restore(args.code_root, args.data_root, args.smoke)

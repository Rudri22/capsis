"""Reproduce the frozen Fall comparison in a new environment and database.

Use a clean reviewed checkout plus an authorized private reviewer bundle.
This script never connects to Google, RESIS, email or an existing application DB.
"""

import argparse
import hashlib
import json
import math
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = {"fixture.json", "inputs.json", "department.csv", "expected.json"}


def digest(path, *, normalized=False):
    content = path.read_bytes()
    if normalized:
        content = content.replace(b"\r\n", b"\n")
    return hashlib.sha256(content).hexdigest()


def compare(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and set(actual) == set(expected) and all(
            compare(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            compare(a, b) for a, b in zip(actual, expected, strict=True))
    if isinstance(expected, bool):
        return isinstance(actual, bool) and actual == expected
    if isinstance(expected, int):
        return isinstance(actual, int) and not isinstance(actual, bool) and actual == expected
    if isinstance(expected, float):
        return isinstance(actual, (int, float)) and math.isclose(
            actual, expected, rel_tol=0, abs_tol=1e-8)
    return actual == expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path,
                        help="A NEW directory for its own venv, database, logs and receipt")
    args = parser.parse_args()
    bundle, output = args.bundle.resolve(), args.output.resolve()
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Use Python 3.12 for this pinned reproduction route")
    if output.exists() or (ROOT / ".env").exists():
        raise ValueError("Use a clean checkout without .env and a new output directory")
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    if manifest["format"] != 1 or set(manifest["files_sha256"]) != FILES:
        raise ValueError("Unexpected reviewer bundle format")
    for name, expected in manifest["files_sha256"].items():
        if digest(bundle / name) != expected:
            raise ValueError("Reviewer input checksum mismatch: " + name)
    for name, expected in manifest["runtime_sha256"].items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT) or digest(path, normalized=True) != expected:
            raise ValueError("Use the reviewed runtime files: " + name)
    output.mkdir(parents=True)
    allowed_env = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP",
                   "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"}
    env = {key: value for key, value in os.environ.items() if key.upper() in allowed_env}
    env.update({"DATABASE_URL": "sqlite:///" + (output / "review.sqlite3").as_posix(),
                "SECRET_KEY": secrets.token_hex(32), "DEBUG": "True",
                "CELERY_TASK_ALWAYS_EAGER": "True", "WORKFLOW_EMAIL_ENABLED": "False",
                "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
                "CAPSIS_PRIVATE_STORAGE": str(output / "private-storage"),
                "ALLOWED_HOSTS": "localhost,127.0.0.1,testserver"})

    def run(command, log):
        with (output / log).open("a", encoding="utf-8") as stream:
            subprocess.run(list(map(str, command)), cwd=ROOT / "web", env=env,
                           stdout=stream, stderr=subprocess.STDOUT, check=True)

    print("Creating an isolated Python environment and installing pinned dependencies...", flush=True)
    run([sys.executable, "-m", "venv", output / "venv"], "setup.log")
    python = output / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run([python, "-m", "pip", "--isolated", "install", "--disable-pip-version-check", "-r",
         ROOT / "web/requirements-reproduction.txt"], "setup.log")
    run([python, "-m", "pip", "check"], "setup.log")
    print("Loading normalized private facts into a fresh database...", flush=True)
    run([python, "manage.py", "migrate", "--noinput"], "execution.log")
    run([python, "manage.py", "loaddata", bundle / "fixture.json"], "execution.log")
    print("Running the frozen tree and downstream allocator...", flush=True)
    run([python, "manage.py", "audit_pipeline_evidence", "--term", manifest["term"],
         "--prepared-inputs", bundle / "inputs.json", "--department-decisions",
         bundle / "department.csv", "--output", output / "audit"], "execution.log")
    result = json.loads((output / "audit/application_evidence.json").read_bytes())
    result["summary"]["tree_allocator"].pop("observed_build_seconds", None)
    expected = json.loads((bundle / "expected.json").read_bytes())
    checks = {name: compare(result[name], value) for name, value in expected.items()}
    print("Recomputing requested-only and stronger standalone headline comparisons...", flush=True)
    run([python, "manage.py", "audit_operational_comparison", "--term", manifest["term"],
         "--prepared-inputs", bundle / "inputs.json", "--department-decisions",
         bundle / "department.csv", "--output", output / "operational-comparison.json"],
        "execution.log")
    operational = json.loads((output / "operational-comparison.json").read_bytes())
    checks["headline_operational_comparison"] = operational["all_checks_passed"]
    receipt = {"matched_expected_results": all(checks.values()), "checks": checks,
               "bundle_manifest_sha256": digest(bundle / "manifest.json"),
               "runtime_sha256": manifest["runtime_sha256"],
               "summary": result["summary"], "tolerance": "Integers exact; floats absolute 1e-8",
               "operational_comparison": operational,
               "execution": "New venv and database; no original .env or host application credentials",
               "independent_human_reviewer_recorded": False,
               "reviewer_note": "A clean-environment self-check is not a fabricated human sign-off."}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"matched_expected_results": receipt["matched_expected_results"],
                      "checks": checks, "receipt": str(output / "receipt.json")}, indent=2))
    if not all(checks.values()):
        raise ValueError("Comparison differs from expected results; inspect the preserved audit and logs")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Reproduction did not pass: {exc}. Keep local logs for review.") from exc

"""Reproduce the frozen selected system and both headline operational rules.

Uses the unchanged, source-pinned core reproducer before adding the paired
requested-only and stronger-policy checks. The authorized core packet is enough;
no fitting libraries, pickle, university accounts or live services are used.
"""

import argparse
import hashlib
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="NEW private run directory")
    args = parser.parse_args()
    bundle, output = args.bundle.resolve(), args.output.resolve()
    subprocess.run([sys.executable, str(ROOT / "scripts/reproduce_fall.py"),
                    "--bundle", str(bundle), "--output", str(output)], cwd=ROOT, check=True)
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP",
               "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"}
    environment = {key: value for key, value in os.environ.items() if key.upper() in allowed}
    environment.update({
        "DATABASE_URL": "sqlite:///" + (output / "review.sqlite3").as_posix(),
        "SECRET_KEY": secrets.token_hex(32), "DEBUG": "True",
        "CELERY_TASK_ALWAYS_EAGER": "True", "WORKFLOW_EMAIL_ENABLED": "False",
        "EMAIL_BACKEND": "django.core.mail.backends.locmem.EmailBackend",
        "CAPSIS_PRIVATE_STORAGE": str(output / "private-storage"),
        "ALLOWED_HOSTS": "localhost,127.0.0.1,testserver",
    })
    python = output / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    command = [python, ROOT / "web/manage.py", "audit_operational_comparison",
               "--term", manifest["term"], "--prepared-inputs", bundle / "inputs.json",
               "--department-decisions", bundle / "department.csv",
               "--output", output / "operational-comparison.json"]
    with (output / "comparison.log").open("w", encoding="utf-8") as stream:
        subprocess.run([str(part) for part in command], cwd=ROOT / "web", env=environment,
                       stdout=stream, stderr=subprocess.STDOUT, check=True)
    report = json.loads((output / "operational-comparison.json").read_bytes())
    core = json.loads((output / "receipt.json").read_bytes())
    receipt = {
        "all_checks_passed": core["matched_expected_results"] and report["all_checks_passed"],
        "selected_system": core["checks"], "operational_comparison": report,
        "core_receipt_sha256": hashlib.sha256((output / "receipt.json").read_bytes()).hexdigest(),
        "runner_sha256_normalized": hashlib.sha256(Path(__file__).read_bytes().replace(
            b"\r\n", b"\n")).hexdigest(),
        "scope": "Recomputed selected system, requested-only rule and stronger standalone rule. "
                 "Same retrospective cohort, snapshot and tolerance; no new blind test claimed.",
    }
    (output / "comparison-receipt.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_checks_passed": receipt["all_checks_passed"],
                      "receipt": str(output / "comparison-receipt.json")}, indent=2))
    if not receipt["all_checks_passed"]:
        raise SystemExit("Headline comparison did not reproduce; keep the logs.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Comparison did not pass: {exc}. Preserve the run logs.") from exc

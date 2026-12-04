"""Create disposable synthetic cases and run real inference, refusal and recovery.

Install web/requirements-reproduction.txt first. No student data, external
services, browser, Docker daemon or existing application database is required.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="NEW private output directory")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise SystemExit("Choose a new output directory; existing data will not be reset.")
    output.mkdir(parents=True)

    def execute(command, logfile):
        with (output / logfile).open("w", encoding="utf-8") as stream, \
                (output / (logfile + ".stderr")).open("w", encoding="utf-8") as errors:
            subprocess.run([str(part) for part in command], cwd=ROOT, check=True,
                           stdout=stream, stderr=errors)

    for name, script in (("scenarios", "audit_review_scenarios.py"),
                         ("recovery", "challenge_team_review.py")):
        fixture = output / name
        execute([sys.executable, ROOT / "web/scripts/prepare_review_task.py", "--output", fixture],
                name + "-setup.log")
        expression = "import runpy; runpy.run_path(" + repr(str(ROOT / "web/scripts" / script)) + \
            ", run_name='__main__')"
        execute([sys.executable, fixture / "manage.py", "shell", "-c", expression], name + ".log")
    scenarios = json.loads((output / "scenarios/scenarios.json").read_bytes())
    # The challenge prints JSON after running the actual endpoints and opening
    # the exported workbook. A nonzero exit above cannot produce a success receipt.
    recovery = json.loads((output / "recovery.log").read_text(encoding="utf-8"))
    receipt = {"synthetic": True, "scenarios": scenarios, "recovery": recovery,
               "all_checks_passed": scenarios["all_checks_passed"]
               and recovery["all_checks_passed"],
               "review_runner_sha256": hashlib.sha256(Path(__file__).read_bytes().replace(
                   b"\r\n", b"\n")).hexdigest(),
               "scope": "Automated application checks; does not claim the reviewer used a browser "
                        "or independently reproduced the historical Fall comparison."}
    (output / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_checks_passed": receipt["all_checks_passed"],
                      "scenario_count": len(scenarios["cases"]),
                      "receipt": str(output / "receipt.json")}, indent=2))
    if not receipt["all_checks_passed"]:
        raise SystemExit("The reviewer checks did not pass.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Review checks failed: {exc}. Preserve the output logs.") from exc

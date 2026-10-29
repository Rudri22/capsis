"""Run the synthetic browser journey and verify persisted decisions. No demo seed required."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--core-only", action="store_true", help="Explicitly exclude unmerged SCRUM-22"
    )
    parser.add_argument(
        "--docker-project", help="Run fixture/database checks in this Compose web service"
    )
    parser.add_argument("--browser-channel", help="Use an installed browser, e.g. chrome")
    args = parser.parse_args()

    def control(operation, fixture):
        command = [sys.executable, str(WEB / "scripts/workflow_fixture.py"), operation]
        if args.docker_project:
            command = [
                "docker",
                "compose",
                "-f",
                str(WEB.parent / "docker-compose.yml"),
                "--project-name",
                args.docker_project,
                "exec",
                "-T",
                "web",
                "python",
                "scripts/workflow_fixture.py",
                operation,
            ]
        result = subprocess.run(
            command,
            input=json.dumps(fixture),
            capture_output=True,
            text=True,
            cwd=WEB,
        )
        if result.returncode:
            raise RuntimeError(f"Synthetic fixture {operation} failed: {result.stderr[-2000:]}")
        return json.loads(result.stdout)

    fixture = control("create", {})
    try:
        # Never label a partial MVP as the full Sprint 2 workflow.
        if not args.core_only:
            raise SystemExit(
                "Full SCRUM-27 sign-off is pending SCRUM-22 dashboard/export integration. "
                "Use --core-only to verify the available login/upload/generation/decision journey."
            )
        print("PARTIAL COVERAGE: SCRUM-22 dashboard/charts/exports are excluded.", flush=True)
        with tempfile.TemporaryDirectory(prefix="capsis-workflow-") as folder:
            fixture_path = Path(folder) / "fixture.json"
            fixture_path.write_text(json.dumps(fixture), encoding="utf-8")
            fixture_path.chmod(0o600)
            node = shutil.which("node")
            if not node:
                raise RuntimeError("Node.js is required for the Playwright browser journey")
            env = os.environ.copy()
            if args.browser_channel:
                env["CAPSIS_BROWSER_CHANNEL"] = args.browser_channel
            subprocess.run(
                [node, str(WEB / "scripts/workflow_browser.mjs"), str(fixture_path)],
                check=True,
                cwd=WEB,
                env=env,
            )
        result = control("verify", fixture)
        assert result == {"saved_requests": 3, "audit_entries": 3}
        print(
            "PASS: core browser journey; database confirms 3 decisions and 3 audit entries."
        )
        print("Full SCRUM-27 remains pending SCRUM-22; no full-MVP pass is claimed.")
    finally:
        control("cleanup", fixture)


if __name__ == "__main__":
    main()

"""Run the synthetic browser journey and verify persisted decisions. No demo seed required."""

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

WEB = Path(__file__).resolve().parents[1]


def workbook_rows(path):
    """Read the actual downloaded XLSX with stdlib only (also runs outside Docker)."""
    ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = [
                "".join(node.itertext())
                for node in ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            ]
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    result = []
    for row in root.findall("x:sheetData/x:row", ns):
        values = []
        for cell in row.findall("x:c", ns):
            column = 0
            for letter in cell.attrib["r"].rstrip("0123456789"):
                column = column * 26 + ord(letter) - ord("A") + 1
            while len(values) < column:
                values.append("")
            assert cell.find("x:f", ns) is None, "Unexpected formula in exported data"
            if cell.attrib.get("t") == "inlineStr":
                inline = cell.find("x:is", ns)
                value = "" if inline is None else "".join(inline.itertext())
            else:
                value = cell.findtext("x:v", default="", namespaces=ns)
                if cell.attrib.get("t") == "s":
                    value = strings[int(value)]
            values[column - 1] = value
        result.append(values)
    return result


def verify_downloads(folder, fixture):
    for role in ("admin", "staff"):
        for kind in ("csv", "xlsx"):
            path = Path(folder) / f"{role}.{kind}"
            if kind == "csv":
                with path.open(encoding="utf-8-sig", newline="") as stream:
                    rows = list(csv.reader(stream))
            else:
                rows = workbook_rows(path)
            assert len(rows) == 4, "Export must contain exactly the selected term's three requests"
            records = {
                dict(zip(rows[0], r, strict=True))["pseudonym"]: dict(zip(rows[0], r, strict=True))
                for r in rows[1:]
            }
            assert set(records) == set(fixture["pseudonyms"])
            for i, pseudonym in enumerate(fixture["pseudonyms"]):
                row = records[pseudonym]
                assert row["term"] == fixture["term_code"] and row["course"] == fixture["course"]
                if role == "admin":
                    assert row["status"] == "suggested" and not row["decision_action"]
                else:
                    assert row["status"] == ("approved", "revised", "rejected")[i]
                    assert row["decision_action"] == ("approve", "revise", "reject")[i]
                    assert row["decision_actor"] == fixture["staff"]["username"]
                    assert row["granted_crn"] == ("SMOKE1", "SMOKE2", "")[i]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--core-only",
        action="store_true",
        help="Only run core screens; exclude reporting explicitly",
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
    fixture["core_only"] = args.core_only
    try:
        # Never label a partial MVP as the full Sprint 2 workflow.
        if not args.core_only and not fixture["reporting"]:
            raise SystemExit(
                "Dashboard/export routes are missing. Use --core-only for partial coverage."
            )
        print(
            "PARTIAL COVERAGE: reporting excluded."
            if args.core_only
            else "FULL COVERAGE: dashboard, charts, term filtering and both exports included.",
            flush=True,
        )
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
            if not args.core_only:
                verify_downloads(folder, fixture)
        result = control("verify", fixture)
        assert result == {
            "saved_requests": 3,
            "audit_entries": 3,
            "export_entries": 0 if args.core_only else 4,
        }
        print("PASS: core browser journey; database confirms 3 decisions and 3 audit entries.")
        print(
            "PARTIAL PASS: core screens only."
            if args.core_only
            else "FULL PASS: filters, charts, CSV/XLSX values and 4 export logs verified."
        )
    finally:
        control("cleanup", fixture)


if __name__ == "__main__":
    main()

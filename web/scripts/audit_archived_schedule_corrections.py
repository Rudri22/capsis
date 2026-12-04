"""Replay the actual archived correction CSVs in an isolated Fall reviewer database."""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openpyxl import load_workbook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new aggregate output path")
    folder, packet = args.demo, args.bundle
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import django

    django.setup()
    from django.conf import settings

    db = Path(settings.DATABASES["default"]["NAME"])
    if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3" or not db.is_file():
        raise ValueError("Use a disposable SQLite reviewer database")
    digest = hashlib.sha256(db.read_bytes()).hexdigest()
    from core.models import Term
    from workflow import demo_tree, pr70
    from workflow import department_schedules as ds
    from workflow.application_evidence import audit_timetables, summarize
    from workflow.management.commands.audit_pipeline_evidence import department_state
    from workflow.physical_capacity import ledger

    term = Term.objects.get(code="202710")
    roster = demo_tree._roster(term)
    prepared = json.loads((packet / "inputs.json").read_bytes())
    artifact = json.loads(demo_tree.ARTIFACT.read_bytes())
    with (packet / "department.csv").open(encoding="utf-8-sig") as stream:
        department = {r["request_id"]: r for r in csv.DictReader(stream)}
    before_state = department_state(term, roster)
    w = load_workbook(folder / "Form Requests FALL 2026-2027.xlsx", read_only=True)
    rows = w.active.values
    headers = next(rows)
    forms = {(r["student"], r["course"]): str(r["request_id"]) for r in
             (dict(zip(headers, row, strict=False)) for row in rows)}
    w.close()
    w = load_workbook(folder / "Student Registrations FALL 2026-2027 - Filtered.xlsx",
                      read_only=True, data_only=True)
    rows = w.active.values
    key_index = list(next(rows)).index("ID")
    original_ids = {ds.scalar(row[key_index]) for row in rows}
    w.close()
    corrections = {}
    for file in sorted((folder / "Schedule corrections").glob("*.csv")):
        course, alias, _ = file.stem.split(" - ")
        reference = forms[alias, course]
        request = roster[reference]
        assert prepared["requests"][reference]["student"] == request.student.pseudonym
        report = ds.preview(file.read_bytes(), file.name, term)
        assert report["issue_count"] == 0 and report["students"] == 1
        with file.open(encoding="utf-8-sig") as stream:
            raw = list(csv.DictReader(stream))
        assert len({r["ID"] for r in raw}) == 1
        assert all(ds.scalar(r["ID"]) not in original_ids for r in raw)
        crns = sorted({r["CRN"].strip() for r in raw})
        corrections[request.student_id] = (crns, bool(report["timing_reviews"]))
    assert len(corrections) == 3
    snapshot = term.resis_snapshots.first()
    archive = ds.review_schedule
    selected = [r for r in roster.values() if r.student_id in corrections]
    assert len(selected) == 3
    results = {}
    for phase in ("before", "verified_only", "timing_assumed"):
        def schedule(student, semester, phase=phase):
            if student.pk not in corrections:
                return archive(student, semester)
            crns, timing_open = corrections[student.pk]
            if phase == "before" or (phase == "verified_only" and timing_open):
                return [], False, None, True
            record = SimpleNamespace(
                term=semester, crns=crns, batch=SimpleNamespace(snapshot=snapshot, stats={}),
            )
            return ds.resolved_sections(record), True, None, False
        with patch.object(ds, "review_schedule", side_effect=schedule), patch(
            "workflow.application_evidence.review_schedule", side_effect=schedule
        ):
            run = pr70.build(term, roster, artifact, prepared, existing_reviews={},
                             existing_recommendations={})
            assert run["recommendations"] == run["tree_predictions"]
            summary, result_rows = summarize(
                term, roster, run, department, ledger(term, replay=True),
            )
            safety = audit_timetables(term, roster, run)
        own = [(req, row) for req, row in zip(roster.values(), result_rows, strict=True)
               if req.student_id in corrections]
        results[phase] = {
            "whole_cohort_supported": summary["offers_or_confirmations"],
            "selected_supported": sum(row["offered"] for _, row in own),
            "selected_review_reasons": dict(Counter(
            run["allocations"][str(req.pk)]["review"]
            for req, row in own if not row["offered"]
            )),
            "known_conflicts": safety["overlaps_with_supplied_existing_schedule"]
            + safety["new_suggestion_pair_overlaps"],
        }
    assert before_state == department_state(term, roster)
    assert digest == hashlib.sha256(db.read_bytes()).hexdigest()
    report = {
        "correction_students": len(corrections),
        "rows": sum(len(crns) for crns, _ in corrections.values()),
        "students_with_open_timing_review": sum(open_ for _, open_ in corrections.values()),
        "phases": results,
        "scope": (
            "Archived-source counterfactual with frozen model features. timing_assumed is a "
            "sensitivity test without staff timing confirmation. Department records unchanged."
        ),
    }
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")



if __name__ == "__main__":
    main()

"""Inspect supplied CSV schemas and prepare a private, local GNN handoff folder.

Never changes source files or the pseudonym mapping. Exported evidence is post-decision;
it must not become GNN input. No real data belongs in git.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

TEMPLATES = {
    "registration_history": ["term_code", "student", "crn", "course", "action", "activity_date"],
    "opening_registrations": ["term_code", "student", "crn", "course", "snapshot_date"],
    "seat_snapshots": ["term_code", "crn", "date", "enrolled", "capacity"],
    "completed_courses": ["student", "course", "term_completed", "passed"],
    "decision_reasons": ["request_id", "reason"],
    "room_slots": ["term_code", "room", "capacity", "days", "start_time", "end_time", "in_use"],
    "instructor_slots": ["term_code", "instructor", "days", "start_time", "end_time", "in_use"],
}


def prepare(clean: Path, resis: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    templates = output / "intake_templates"
    templates.mkdir(exist_ok=True)
    for name, cols in TEMPLATES.items():
        pd.DataFrame(columns=cols).to_csv(templates / f"{name}.csv", index=False)
    schemas = {}
    for folder in (clean, resis):
        for file in sorted(folder.glob("*.csv")):
            schemas[f"{folder.name}/{file.name}"] = list(pd.read_csv(file, nrows=0).columns)
    sections = pd.read_csv(clean / "sections.csv")
    meetings = pd.read_csv(clean / "meetings.csv")
    keys = ["term_code", "crn"]
    metadata = sections[keys + ["room_capacity", "instructor"]].drop_duplicates(keys)
    bookings = meetings.merge(metadata, on=keys, how="left", validate="many_to_one")

    def clock(values):
        return values.map(lambda n: f"{int(n) // 60:02d}:{int(n) % 60:02d}" if pd.notna(n) else "")

    bookings["start_time"] = clock(bookings.start_minute)
    bookings["end_time"] = clock(bookings.end_minute)
    bookings["in_use"] = "yes"
    bookings["coverage"] = "known departmental bookings only; gaps are not confirmed campus availability"
    # Capacity here is section-associated; retain provenance rather than claiming a room census.
    bookings["capacity_source"] = "clean section room_capacity"
    rooms = bookings[["term_code", "room", "room_capacity", "days", "start_time", "end_time",
                      "in_use", "coverage", "capacity_source"]].rename(columns={"room_capacity": "capacity"})
    rooms.drop_duplicates().to_csv(output / "known_room_bookings.csv", index=False)
    bookings[["term_code", "instructor", "days", "start_time", "end_time", "in_use", "coverage"]].drop_duplicates().to_csv(
        output / "known_instructor_bookings.csv", index=False
    )
    decisions = pd.read_csv(clean / "decisions.csv")
    overrides = pd.read_csv(clean / "overrides.csv")
    codes = overrides.groupby(["term_code", "student", "course"]).override_code.agg(
        lambda s: ";".join(sorted(set(s.dropna().astype(str))))
    ).rename("observed_override_codes").reset_index()
    evidence = decisions.merge(codes, on=["term_code", "student", "course"], how="left")
    evidence["usage"] = "post-decision label evidence only; not staff-authored causal reasons"
    evidence[["request_id", "term_code", "staff_status", "label_source",
              "observed_override_codes", "usage"]].to_csv(output / "decision_evidence.csv", index=False)
    report = {
        "schemas": schemas,
        "status": {
            "registration_history": "not found in supplied exports; request from AUB",
            "request_time_seats": "not found in supplied exports; request dated snapshots",
            "confirmed_department_policy": "not supplied; ask staff to confirm hard/waivable rules and limits",
            "rooms_and_instructors": "partial: departmental bookings exported; campus availability unknown",
            "completed_courses": "not found in supplied exports; request pass/fail history without grades",
            "decision_reasons": "partial: status and override evidence exported; explicit reasons not supplied",
            "202710": "present but provisional; obtain completed-term decisions before evaluation",
        },
        "terms": {str(k): int(v) for k, v in decisions.groupby("term_code").size().items()},
        "privacy": "Local only. Reuse clean-data student pseudonyms through the existing private mapping.",
    }
    (output / "availability.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (output / "REQUEST_TO_AUB.md").write_text(
        "# Draft request to AUB (not sent)\n\n"
        "Please provide the following for 202520, 202610, 202620 and 202710 using the same "
        "student pseudonyms as the clean exports. Share through the existing private channel, "
        "keep all records out of git, and do not provide grades. Header-only CSV templates are attached locally.\n\n"
        "1. Dated registration add/drop history (timestamps preferred), or the registered-section "
        "snapshot on the date each term's override form opened. Include form-opening timestamps.\n"
        "2. Dated section enrollment/capacity snapshots, including an initial enrollment baseline "
        "if history is incremental rather than complete.\n"
        "3. Staff-confirmed hard versus waivable prerequisites, standing, major/class restrictions; "
        "actual added-seat/room caps; minimum demand and room/instructor requirements for a new "
        "section; written priority order. Current model estimates are not confirmed policy.\n"
        "4. Full room/instructor availability, including other departments and non-teaching constraints. "
        "We already have partial departmental teaching bookings.\n"
        "5. Completed-course pass/fail history for requesting students (course and completion term; no grades).\n"
        "6. Recorded decision reasons keyed by request_id. Existing staff status/override codes provide "
        "only partial evidence.\n"
        "7. A final, dated 202710 decision export once the term is complete; current decisions are provisional.\n\n"
        "If any item is unavailable, please confirm that explicitly. Synthetic scenarios are for "
        "pretraining/stress tests only and will not substitute for this evidence.\n",
        encoding="utf-8",
    )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--clean", required=True, type=Path)
    p.add_argument("--resis", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    args = p.parse_args()
    report = prepare(args.clean, args.resis, args.out)
    print(json.dumps({"status": report["status"], "output": str(args.out.resolve())}, indent=2))


if __name__ == "__main__":
    main()

"""Conservative schedule candidates, never certified request-time snapshots.

Run: python -m capsis_data.request_time --clean PATH --out NEW_DIRECTORY
Final schedules and decisions stay unchanged. Only CRNs recorded as granted placements
for each student/term are removed. All other sections are retained. What remains is
still a final-schedule observation: drops, swaps and their dates cannot be recovered.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

PROVENANCE = "partial_reconstruction_from_final"


def reconstruct(requests, decisions, enrollments, meetings, sections):
    """Copy final schedules without known granted sections for ALL of a student's requests.

    Keep rejected, pending and already-registered sections. If a successful decision lacks
    a CRN, flag it rather than guessing a section or deleting the whole course. No dates,
    dropped courses or prior sections are invented.
    """
    req = requests.copy().fillna("")
    dec = decisions.copy().fillna("")
    enr = enrollments.copy().fillna("")
    meet = meetings.copy().fillna("")
    sec = sections.copy().fillna("")
    for frame in (req, dec, enr, meet, sec):
        for col in ("term_code", "student", "crn", "placed_crn"):
            if col in frame:
                frame[col] = frame[col].astype(str)
    requesters = set(zip(req.term_code, req.student, strict=True))
    placed = {}
    unidentified = {}
    for row in dec.to_dict("records"):
        key = row["term_code"], row["student"]
        if key not in requesters or not row.get("outcome", "").startswith("placed"):
            continue
        if row.get("placed_crn"):
            placed.setdefault(key, set()).add(row["placed_crn"])
        else:
            unidentified[key] = unidentified.get(key, 0) + 1
    enr = enr.drop_duplicates(["term_code", "student", "crn"]).copy()
    reasons = []
    for row in enr.to_dict("records"):
        key = row["term_code"], row["student"]
        reasons.append(
            "recorded_granted_section" if row["crn"] in placed.get(key, set()) else ""
        )
    enr["removal_reason"] = reasons
    # Limit the export to requesters. Background students are not a request-time occupancy.
    requester = [(t, s) in requesters for t, s in zip(enr.term_code, enr.student, strict=True)]
    enr = enr.loc[requester]
    removed = enr[enr.removal_reason.ne("")].copy()
    retained = enr[enr.removal_reason.eq("")].drop(columns="removal_reason").copy()
    keys = retained[["term_code", "student", "crn"]]
    retained_meetings = meet.merge(keys, on=["term_code", "student", "crn"], how="inner")
    retained_meetings = retained_meetings.drop_duplicates()
    for frame in (retained, retained_meetings):
        frame["schedule_provenance"] = PROVENANCE
        frame["request_time_verified"] = False
        frame["schedule_complete"] = False
        frame["as_of"] = ""
    counts = enr.groupby(["term_code", "student"]).size().to_dict()
    kept = retained.groupby(["term_code", "student"]).size().to_dict()
    coverage = []
    for row in req.to_dict("records"):
        key = row["term_code"], row["student"]
        original = int(counts.get(key, 0))
        n = int(kept.get(key, 0))
        coverage.append({
            "term_code": key[0], "student": key[1], "request_id": row["request_id"],
            "request_submitted_at": row.get("start_time", ""),
            "final_enrollment_rows": original, "removed_rows": original - n,
            "retained_candidate_rows": n, "grants_without_known_crn": unidentified.get(key, 0),
            "request_time_verified": False,
            "schedule_complete": False, "as_of": "",
            "status": PROVENANCE if original else "no_final_schedule_available",
        })
    return retained, retained_meetings, removed, pd.DataFrame(coverage)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clean", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    # A new directory is required: never overwrite source CSVs or earlier reconstructions.
    args.out.mkdir(parents=True, exist_ok=False)
    names = ["requests", "decisions", "enrollments", "enrollment_meetings", "sections"]
    files = {name: args.clean / f"{name}.csv" for name in names}
    frames = {name: pd.read_csv(path, dtype=str, keep_default_na=False)
              for name, path in files.items()}
    result = reconstruct(frames["requests"], frames["decisions"], frames["enrollments"],
                         frames["enrollment_meetings"], frames["sections"])
    outputs = [
        "schedules_without_granted_sections", "meetings_without_granted_sections",
        "removed_granted_sections", "request_schedule_coverage",
    ]
    for name, frame in zip(outputs, result, strict=True):
        frame.to_csv(args.out / f"{name}.csv", index=False)
    manifest = {
        "provenance": PROVENANCE, "request_time_verified": False,
        "schedule_complete": False,
        # department rule, 2 November 2026: final schedule minus granted sections = schedule at
        # request time; capsis_model uses the copies only when asked (evaluate --schedules)
        "suitable_for_model_inputs": True,
        "model_input_mode": "opt-in only (capsis_model evaluate --schedules); "
                            "never a default input",
        "department_rule": "2026-11-02: final schedule minus granted sections = "
                           "schedule at request time",
        "source_sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest()
                          for name, path in files.items()},
        "terms": {},
    }
    for term in sorted(frames["requests"].term_code.unique()):
        manifest["terms"][term] = {name: int(frame.term_code.eq(term).sum())
                                   for name, frame in zip(outputs, result, strict=True)}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (args.out / "README.md").write_text(
        "# Partial schedule reconstruction\n\n"
        "These are NOT verified schedules at request time. Only sections identified by a "
        "recorded granted-placement CRN were removed per student/term, across all their "
        "requests. All other final-schedule sections are retained. Already-registered and "
        "rejected outcomes do not remove a section. Successful decisions without a CRN "
        "are flagged in coverage instead of guessing. "
        "Retained rows are still final-schedule observations: unrelated later additions, "
        "dropped courses and swaps cannot be recovered. An empty result is not evidence "
        "of an empty schedule. Dates were not invented.\n\n"
        "The department confirmed on 2 November 2026 that the final schedule minus the "
        "granted sections is the schedule at request time. On that basis capsis_model uses "
        "schedules_without_granted_sections.csv and meetings_without_granted_sections.csv as an "
        "opt-in model input (evaluate --schedules: schedule columns and request-time clashes). "
        "They are never part of the default inputs and are not for occupancy or the live staff "
        "timetable. Original final schedules and decisions were preserved. The removal audit "
        "(removed_granted_sections.csv) uses decisions and is never a model input.\n\n"
        "Needed for verified schedules: an opening registration snapshot plus complete "
        "dated ADD/DROP events through each request, or a complete per-request snapshot "
        "with as-of timestamp, student pseudonym, term, course, CRN and meeting times.\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest["terms"], indent=2))


if __name__ == "__main__":
    main()

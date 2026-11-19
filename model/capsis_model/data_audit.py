"""Build private evidence tables from historical exports without changing sources.

These tables describe observations and missing evidence; they do not certify a
request-time snapshot or supply invented eligibility, seat budgets or holdings.
"""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .schedules import (
    _true,
    clock_minutes,
    merge_section_meetings,
    request_time_clashes,
    timed_meetings,
    validate_copy_provenance,
)

SOURCES = {
    "clean": {
        "requests": "requests.csv",
        "decisions": "decisions.csv",
        "options": "options.csv",
        "sections": "sections.csv",
        "meetings": "meetings.csv",
    },
    "schedules": {
        "schedules": "schedules_without_granted_sections.csv",
        "schedule_meetings": "meetings_without_granted_sections.csv",
        "coverage": "request_schedule_coverage.csv",
    },
    "resis": {"resis_sections": "sections.csv", "resis_meetings": "meetings.csv"},
}


def _normalize(frame):
    frame = frame.copy()
    for column in ("term_code", "crn", "candidate_crn", "requested_crn", "placed_crn"):
        if column in frame:
            frame[column] = (
                frame[column].fillna("").astype(str).str.replace(r"\.0$", "", regex=True)
            )
    return frame


def _counts(series):
    return {str(k): int(v) for k, v in series.value_counts(dropna=False).items()}


def _groups(frame, keys):
    return {key: rows for key, rows in frame.groupby(keys, dropna=False)}


def _values(rows, column):
    if column not in rows:
        return []
    return sorted({str(v) for v in rows[column] if pd.notna(v) and str(v).strip()})


def build_audit(tables):
    t = {name: _normalize(frame) for name, frame in tables.items()}
    validate_copy_provenance(t["schedules"])
    validate_copy_provenance(t["schedule_meetings"], "meeting")
    req, dec, coverage = t["requests"], t["decisions"], t["coverage"]
    for name, frame in (("requests", req), ("decisions", dec), ("coverage", coverage)):
        if frame.request_id.eq("").any() or not frame.request_id.is_unique:
            raise ValueError(
                f"{name}: request IDs must be nonempty and unique; resolve source conflicts"
            )
    request_lookup = req.set_index("request_id")
    for name in ("decisions", "coverage", "options"):
        frame = t[name]
        if not frame.request_id.isin(request_lookup.index).all():
            raise ValueError(f"{name}: unlinked request IDs need reconciliation")
        for column in ("term_code", "student", "course"):
            if column in frame:
                expected = frame.request_id.map(request_lookup[column])
                if frame[column].ne(expected).any():
                    raise ValueError(f"{name}: {column} disagrees with its request")
    # Never use section_from as the section a student held: that column records
    # how the department's assigned CRN was resolved (note_crn/schedule/etc.).
    decision = dec.set_index("request_id")
    cov = coverage.set_index("request_id")
    held = _groups(t["schedules"], ["term_code", "student"])
    request_rows = []
    for row in req.to_dict("records"):
        rid, term, student, course = (
            row[c] for c in ("request_id", "term_code", "student", "course")
        )
        observation = held.get((term, student), pd.DataFrame())
        course_codes = {course, row.get("cross_listed_as", "")} - {""}
        possible = (
            observation[observation.course.isin(course_codes)]
            if "course" in observation
            else pd.DataFrame()
        )
        history = decision.loc[rid] if rid in decision.index else pd.Series(dtype=object)
        evidence = cov.loc[rid] if rid in cov.index else pd.Series(dtype=object)
        outcome = history.get("outcome", "unknown")
        final_rows = pd.to_numeric(evidence.get("final_enrollment_rows"), errors="coerce")
        retained = pd.to_numeric(evidence.get("retained_candidate_rows"), errors="coerce")
        key = json.dumps([term, student, course], separators=(",", ":"))
        request_rows.append(
            {
                "request_id": rid,
                "term_code": term,
                "student": student,
                "course": course,
                "student_course_group": hashlib.sha256(key.encode()).hexdigest(),
                "department_outcome": outcome,
                "department_label_source": history.get("label_source", "unknown"),
                "department_label_confidence": history.get("label_confidence", "unknown"),
                "schedule_evidence": "partial_reconstruction_from_final"
                if pd.notna(final_rows) and final_rows > 0
                else "no_final_schedule_available"
                if final_rows == 0
                else "missing_coverage",
                "schedule_is_empty_verified": False,
                "source_request_time_verified": _true(evidence.get("request_time_verified")),
                "source_schedule_complete": _true(evidence.get("schedule_complete")),
                "source_as_of": evidence.get("as_of", ""),
                "emptied_reconstruction_requires_review": bool(
                    pd.notna(final_rows) and final_rows > 0 and retained == 0
                ),
                "reconstructed_same_course_crns": " ".join(_values(possible, "crn")),
                "course_holding_evidence": "possible_holding_in_reconstruction"
                if len(possible)
                else "unknown_at_request_time",
                "access_effect": "staff_reports_existing_access"
                if outcome == "already_registered"
                else "duplicate_or_withdrawn"
                if outcome in ("duplicate", "withdrawn")
                else "unknown_at_request_time",
                "petition_submitted": _true(row.get("has_petition")),
                "approved_exception_at_request_time": "unknown",
                "verified_eligibility": "unknown",
                "recorded_priority": "unknown",
                "request_time_snapshot": "missing",
            }
        )
    requests = pd.DataFrame(request_rows)
    requests["requests_in_student_course_group"] = requests.groupby(
        "student_course_group"
    ).request_id.transform("size")

    clean, resis = t["sections"], t["resis_sections"]
    cg, rg = _groups(clean, ["term_code", "crn"]), _groups(resis, ["term_code", "crn"])
    cm = _groups(t["meetings"], ["term_code", "crn"])
    resis_meetings = t["resis_meetings"].copy()
    resis_meetings["start_minute"] = resis_meetings.start_24.map(clock_minutes)
    resis_meetings["end_minute"] = resis_meetings.end_24.map(clock_minutes)
    rm = _groups(resis_meetings, ["term_code", "crn"])
    section_rows = []
    for term, crn in sorted(set(cg) | set(rg)):
        key = term, crn
        a, b = cg.get(key, pd.DataFrame()), rg.get(key, pd.DataFrame())
        meetings, resis_times = cm.get(key, pd.DataFrame()), rm.get(key, pd.DataFrame())
        clean_limits = (
            pd.to_numeric(pd.Series(_values(a, "capacity"), dtype=object), errors="coerce")
            .dropna()
            .tolist()
        )
        resis_limits = (
            pd.to_numeric(pd.Series(_values(b, "public_limit"), dtype=object), errors="coerce")
            .dropna()
            .tolist()
        )
        limits = set(clean_limits + resis_limits)
        section_rows.append(
            {
                "term_code": term,
                "crn": crn,
                "observed_courses": " | ".join(
                    sorted(set(_values(a, "course") + _values(b, "course")))
                ),
                "in_clean_inventory": bool(len(a)),
                "in_resis_inventory": bool(len(b)),
                "clean_public_limits": json.dumps(clean_limits),
                "resis_public_limits": json.dumps(resis_limits),
                "public_limit_needs_reconciliation": len(limits) > 1,
                "public_limit_missing": not limits,
                "clean_meeting_rows": len(meetings),
                "resis_meeting_rows": len(resis_times),
                "clean_timing_evidence_complete": timed_meetings(meetings) is not None,
                "resis_timing_evidence_complete": timed_meetings(resis_times) is not None,
                "room_capacities_clean": " | ".join(_values(a, "room_capacity")),
                "room_capacities_resis": " | ".join(_values(b, "tightest_room_capacity")),
                "room_limit_missing_in_both_sources": not (
                    _values(a, "room_capacity") or _values(b, "tightest_room_capacity")
                ),
                "offered_at_request_time": "unknown",
                "starting_enrollment_at_request_time": "unknown",
                "approved_fixed_balancing_target": "unknown",
                "authorized_course_extra_seat_budget": "unknown",
                "historical_extra_seats_are_authorization": False,
            }
        )
    sections = pd.DataFrame(section_rows)
    opts = t["options"].copy()
    opts["option_id"] = opts.candidate_crn.where(~opts.is_new_section_option.map(_true), "NEW")
    merged_meetings = merge_section_meetings(t["meetings"], t["resis_meetings"])
    observed = request_time_clashes(
        opts, req, t["schedules"], t["schedule_meetings"], merged_meetings
    )
    raw = pd.to_numeric(opts.clash_minutes, errors="coerce")
    option_audit = opts[["request_id", "term_code", "student", "course", "option_id"]].copy()
    option_audit["raw_clash_minutes"] = raw
    option_audit["reconstructed_clash_minutes"] = observed
    option_audit["clash_evidence"] = np.select(
        [opts.option_id.eq("NEW"), observed.isna(), observed.gt(0)],
        [
            "advisory_without_concrete_timetable",
            "unknown_meeting_or_schedule_evidence",
            "conflict_in_reconstruction",
        ],
        default="no_observed_conflict_in_reconstruction",
    )
    option_audit["verified_feasibility"] = "pending_evidence"
    summary = {
        "requests": len(requests),
        "options": len(opts),
        "section_inventory_union": len(sections),
        "sections_only_in_resis": int(
            (~sections.in_clean_inventory & sections.in_resis_inventory).sum()
        ),
        "sections_only_in_clean": int(
            (sections.in_clean_inventory & ~sections.in_resis_inventory).sum()
        ),
        "public_limit_conflicts": int(sections.public_limit_needs_reconciliation.sum()),
        "missing_public_limits": int(sections.public_limit_missing.sum()),
        "sections_missing_room_limits_in_both_sources": int(
            sections.room_limit_missing_in_both_sources.sum()
        ),
        "clean_sections_without_complete_timing": int(
            (sections.in_clean_inventory & ~sections.clean_timing_evidence_complete).sum()
        ),
        "schedule_evidence": _counts(requests.schedule_evidence),
        "emptied_reconstructions_requiring_review": int(
            requests.emptied_reconstruction_requires_review.sum()
        ),
        "requests_with_possible_existing_course": int(
            requests.reconstructed_same_course_crns.ne("").sum()
        ),
        "department_outcomes": _counts(requests.department_outcome),
        "petition_submitted_without_approval_evidence": int(requests.petition_submitted.sum()),
        "requests_in_repeated_student_course_groups": int(
            requests.requests_in_student_course_group.gt(1).sum()
        ),
        "clash_evidence": _counts(option_audit.clash_evidence),
        "raw_zero_clashes_now_unknown": int(
            (raw.eq(0) & observed.isna() & opts.option_id.ne("NEW")).sum()
        ),
        "sections_with_incompatible_timetable_exports": int(
            merged_meetings.loc[merged_meetings.meeting_evidence_issue.ne(""), ["term_code", "crn"]]
            .drop_duplicates()
            .shape[0]
        ),
        "candidates_certified_by_this_audit": 0,
        "interpretation": "Historical-source evidence audit; unknowns remain unresolved. No allocation was certified.",
        "requests_by_term": _counts(requests.term_code),
    }
    return {
        "request_evidence": requests,
        "section_inventory": sections,
        "option_evidence": option_audit,
    }, summary


def run_audit(clean, schedules, resis, out):
    roots = {
        "clean": Path(clean).resolve(),
        "schedules": Path(schedules).resolve(),
        "resis": Path(resis).resolve(),
    }
    destination = Path(out).resolve()
    if destination.exists():
        raise ValueError("Choose a fresh output directory; previous evidence is preserved")
    if any(destination == p or p in destination.parents for p in roots.values()):
        raise ValueError("Audit output must be outside the source directories")
    files = {
        name: (group, roots[group] / filename)
        for group, names in SOURCES.items()
        for name, filename in names.items()
    }

    def hashes():
        return {
            name: hashlib.sha256(path.read_bytes()).hexdigest() for name, (_, path) in files.items()
        }

    before = hashes()
    tables = {
        name: pd.read_csv(path, dtype=str, keep_default_na=False)
        for name, (_, path) in files.items()
    }
    frames, summary = build_audit(tables)
    after = hashes()
    if before != after:
        raise ValueError("Source files changed during the audit; results were not saved")
    destination.mkdir(parents=True)
    for name, frame in frames.items():
        frame.to_csv(destination / f"{name}.csv", index=False)
    (destination / "evidence_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    report = [
        "# Request-time evidence audit",
        "",
        summary["interpretation"],
        "",
        "| Finding | Count |",
        "|---|---:|",
    ]
    report += [f"| {key} | {value} |" for key, value in summary.items() if isinstance(value, int)]
    report += ["", "## Schedule coverage", ""]
    report += [f"- {key}: {value}" for key, value in summary["schedule_evidence"].items()]
    report += [
        "",
        "## Evidence still needed",
        "",
        "- Dated student registrations and complete ADD/DROP/move history, or complete per-request snapshots.",
        "- Approved exceptions, applicable restrictions, academic history and recorded access priorities.",
        "- Complete offered inventory and all mandatory meeting/room facts, including verified asynchronous modes.",
        "- Starting enrollment, fixed approved balancing targets and extra-seat budgets per course.",
        "- Concrete authorized new-section proposals with staffing, room, timetable and opening budgets.",
        "",
        "Original decisions and source files were preserved. Historical extra seats are not authorizations.",
        "Request-level and option-level CSVs are private. Only this aggregate report and hashes may be committed.",
    ]
    (destination / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    outputs = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in destination.iterdir()
        if p.is_file()
    }
    manifest = {
        "schema_version": 1,
        "source_sha256_before": before,
        "source_sha256_after": after,
        "source_rows": {name: len(frame) for name, frame in tables.items()},
        "output_sha256": outputs,
        "python": sys.version.split()[0],
        "pandas": pd.__version__,
        "code_sha256": {
            Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in (__file__, request_time_clashes.__code__.co_filename)
        },
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return summary

"""Summarize existing private evidence for PR 55; never fit, score or allocate."""

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

WORK = Path(__file__).resolve().parent
MODEL = WORK.parent
TERMS = ("202520", "202610", "202620")
SOURCE_FILES = {
    "requests": "clean/requests.csv", "decisions": "clean/decisions.csv",
    "options": "clean/options.csv", "sections": "clean/sections.csv",
    "meetings": "clean/meetings.csv",
    "schedules": "request_time/schedules_without_granted_sections.csv",
    "schedule_meetings": "request_time/meetings_without_granted_sections.csv",
    "coverage": "request_time/request_schedule_coverage.csv",
    "resis_sections": "resis/sections.csv", "resis_meetings": "resis/meetings.csv",
}
GAPS = (
    ("Intake and decision cutoff", "unverified",
     "Complete term request roster, duplicate/withdrawal rules, intake freeze and decision cutoff, with dated source references."),
    ("Student schedules and existing holdings", "reconstructed or missing",
     "Complete pre-decision student/CRN snapshots and all mandatory meetings, or an opening snapshot plus dated ADD/DROP/move history; explicitly verified empty schedules."),
    ("Starting section and shared-room occupancy", "not established",
     "Pre-decision enrollment for every offered section and every shared resource, including background students outside the request pool."),
    ("Inventory and applicable limits", "historical observations only",
     "Complete offered inventory at cutoff, applicable public limits, fixed balance denominators, physical room limits and cross-list/shared-room constraints with effective dates."),
    ("Authorized extra seats and openings", "not established",
     "Department-approved per-course extra-seat budgets, including explicit zero, and any concrete authorized new-section proposals. Historical excess enrollment is not authorization."),
    ("Eligibility, priorities and exceptions", "not established",
     "Applicable restrictions, verified eligibility, dated approved exceptions, existing course holdings and recorded priorities; a petition submission does not establish approval."),
    ("Department comparison decisions", "recorded outcomes available; reconciliation pending",
     "Exact final department allocations/CRNs for the complete agreed cohort, separate from model inputs, with version/source and treatment of pending, duplicate, withdrawn and already-registered requests."),
    ("Full-roster scoring and adapter", "not implemented for verified full semester",
     "Request-time values for the unchanged 34 predictors across the entire agreed roster; audited holdings/transfers/proposal support and a documented four-action-score-to-candidate tie-break mapping that preserves every feasible section."),
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def development_rows(path):
    """Ignore protected rows before reading identities or evidence fields."""
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("CSV headers must be present and unique")
        return [row for row in reader if row["term_code"] in TERMS]


def summarize(requests, reference, inventory):
    def keyed(rows):
        result = {}
        for row in rows:
            key = row["request_id"]
            if not key or key in result:
                raise ValueError("Request IDs must be nonempty and unique")
            if not row["student"] or not row["course"]:
                raise ValueError("Missing request identity")
            result[key] = row
        return result

    pool, original = keyed(requests), keyed(reference)
    for key, row in original.items():
        if key not in pool or any(row[k] != pool[key][k] for k in ("term_code", "student", "course")):
            raise ValueError("Frozen reference and audited request identities differ")
    result = {}
    for term in TERMS:
        rows = [r for r in pool.values() if r["term_code"] == term]
        sections = [r for r in inventory if r["term_code"] == term]
        count = sum(r["term_code"] == term for r in original.values())
        result[term] = {
            "recorded_request_rows": len(rows),
            "recorded_students": len({r["student"] for r in rows}),
            "frozen_reference_requests": count,
            "outside_frozen_reference": len(rows) - count,
            "schedule_evidence": dict(sorted(Counter(r["schedule_evidence"] for r in rows).items())),
            "audit_request_time_snapshot_status": dict(sorted(Counter(r["request_time_snapshot"] for r in rows).items())),
            "observed_section_union": len(sections),
            "public_limit_conflicts": sum(r["public_limit_needs_reconciliation"] == "True" for r in sections),
            "missing_room_limits_in_both_sources": sum(r["room_limit_missing_in_both_sources"] == "True" for r in sections),
            "status": "blocked_pending_verified_inputs",
        }
    return result


def prepare(audit, study, out, data_root=None):
    if out.exists():
        raise ValueError("Choose a fresh output directory; prior runs are preserved")
    evidence = json.loads((audit / "manifest.json").read_text())
    study_manifest = json.loads((study / "manifest.json").read_text())
    completed = json.loads((study / "completed.json").read_text())
    if digest(study / "results.json") != completed["results_sha256"]:
        raise ValueError("Completed study results changed")
    if evidence["source_sha256_before"] != evidence["source_sha256_after"]:
        raise ValueError("Existing evidence audit has inconsistent source hashes")
    if data_root is None:
        candidates = [Path(p).parent.parent for p in study_manifest["source_and_code_sha256"]
                      if Path(p).name == "requests.csv" and Path(p).parent.name == "clean"]
        if len(candidates) != 1:
            raise ValueError("Cannot identify the original source root")
        data_root = candidates[0]
    paths = {"source/" + name: data_root / relative for name, relative in SOURCE_FILES.items()}
    for name in SOURCE_FILES:
        if digest(paths["source/" + name]) != evidence["source_sha256_before"][name]:
            raise ValueError("Historical sources changed since evidence audit: " + name)
    for name in ("request_evidence.csv", "section_inventory.csv", "option_evidence.csv"):
        if digest(audit / name) != evidence["output_sha256"][name]:
            raise ValueError("Saved evidence table changed: " + name)
        paths["audit/" + name] = audit / name
    if digest(study / "reference34.csv") != study_manifest["output_sha256"]["reference34.csv"]:
        raise ValueError("Frozen reference CSV changed")
    paths.update({"reference34": study / "reference34.csv", "audit_manifest": audit / "manifest.json",
                  "study_manifest": study / "manifest.json", "study_receipt": study / "completed.json",
                  "study_results": study / "results.json", "preparer": Path(__file__)})
    # Freeze an existing chronological 34-input bundle; never deserialize or refit it here.
    bundle = study / "full34/forward_202620.joblib"
    membership = study / "full34/forward_202620_membership.json"
    paths.update({"fixed_forward_bundle": bundle, "fixed_forward_membership": membership,
                  "canonical_engine": MODEL.parent / "web/capsis_allocation/engine.py",
                  "snapshot_adapter": MODEL / "capsis_model/allocation_plan.py"})
    before = {name: digest(path) for name, path in paths.items()}
    requests = development_rows(audit / "request_evidence.csv")
    reference = development_rows(study / "reference34.csv")
    inventory = development_rows(audit / "section_inventory.csv")
    summary = summarize(requests, reference, inventory)
    if before != {name: digest(path) for name, path in paths.items()}:
        raise ValueError("Sources changed during readiness preparation")
    out.mkdir(parents=True)
    def json_write(name, value):
        (out / name).write_text(
            json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    json_write("readiness.json", {"status": "blocked_pending_verified_inputs", "terms": summary,
                                  "model_fitted": False, "model_scored": False, "solver_run": False,
                                  "holdout_scored": False, "selected_focus_term": "202620"})
    with (out / "private_request_scope.csv").open("w", encoding="utf-8", newline="") as handle:
        names = ["request_id", "term_code", "student", "course", "in_frozen_reference"]
        writer = csv.DictWriter(handle, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        ids = {r["request_id"] for r in reference}
        writer.writerows({**{k: r[k] for k in names[:-1]}, "in_frozen_reference": r["request_id"] in ids}
                         for r in requests)
    json_write("pinned_model.json", {
        "artifact": str(bundle.resolve()), "sha256": before["fixed_forward_bundle"],
        "meaning": "Existing full34 forward-202620 bundle; tree component proposed for later validation, never loaded or changed here",
        "full_roster_coverage_and_training_overlap": "Must be rechecked before scoring the expanded complete roster",
        "new_section_probabilities": "Four-action probabilities are not per-section probabilities",
    })
    lines = ["# Full-semester allocation readiness", "",
             "Status: BLOCKED pending verified request-time evidence. No model fitted or scored; no solver run.",
             "The counts below summarize saved evidence whose source hashes still match the available exports.",
             "Recorded rows do not establish a complete intake. Missing optimizer metrics are N/A, never zero.", "",
             "| Term | Recorded requests | Frozen 34-input cohort | Outside that cohort | Reconstructed schedules | No final schedule |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for term, item in summary.items():
        c = item["schedule_evidence"]
        lines.append(f"| {term} | {item['recorded_request_rows']} | {item['frozen_reference_requests']} | {item['outside_frozen_reference']} | {c.get('partial_reconstruction_from_final', 0)} | {c.get('no_final_schedule_available', 0)} |")
    lines += ["", "Focus term: Spring 2025-26 (202620), the latest development term; not yet an eligible verified semester.",
              "The existing chronological full34 model bundle is pinned by hash, without fitting or scoring.",
              "The 930-request classifier cohort must not replace a complete semester roster.", "",
              "## Department evidence and implementation needed", "",
              "| Requirement | Available evidence status | Needed |", "| --- | --- | --- |"]
    lines += [f"| {name} | {status} | {needed} |" for name, status, needed in GAPS]
    lines += ["", "## Comparison remains pending", "",
              "| Arm | Course access | Per-course balance gap | Requested-section matches | Review queue | Optimality |",
              "| --- | --- | --- | --- | --- | --- |",
              "| Department | Pending complete agreed cohort and decision reconciliation | Pending verified denominator/occupancy | Pending | Pending | N/A |",
              "| Canonical optimizer without tree | N/A: not run | N/A | N/A | N/A | Not run |",
              "| Same optimizer with fixed tree tie-break | N/A: not run | N/A | N/A | N/A | Not run |", "",
              "Use identical verified facts and feasible choices in both optimizer arms. Preserve every feasible section.",
              "Prioritize course access, then per-course balance, then requested-section matches. Tree scores act only later.",
              "Unplaced requests go to department review; the optimizer does not make final denial decisions.",
              "Report every course losing access or balance, source/exclusion counts, solver bounds and optimality.",
              "The current strict snapshot adapter supports new-course requests only; verified full-semester holdings/moves/proposals require audited support.",
              "Do not reconstruct starting occupancy from later grants or treat historical excess enrollment as an extra-seat budget.",
              "This audit cannot certify a semester, and does not use or score protected/live terms.",
              "private_request_scope.csv and pinned_model.json remain private. Only aggregate findings may be shared.", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    outputs = {p.name: digest(p) for p in out.iterdir() if p.is_file()}
    if before != {name: digest(path) for name, path in paths.items()}:
        raise ValueError("Sources changed before finalizing readiness report")
    json_write("manifest.json", {"schema_version": 1, "source_sha256_before": before,
                               "source_sha256_after": before, "output_sha256": outputs,
                               "scope": list(TERMS), "status": "blocked_pending_verified_inputs"})
    print(f"Readiness report: {out / 'report.md'}")
    print("Evidence gaps recorded; no retraining, scoring, solver run or final holdout evaluation.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, default=MODEL / "outputs/request_evidence/review56_audit")
    parser.add_argument("--study", type=Path, default=WORK / "outputs/13_observed_course_demand_fixed")
    parser.add_argument("--out", type=Path, default=WORK / "outputs/14_full_semester_readiness")
    parser.add_argument("--data-root", type=Path)
    args = parser.parse_args()
    prepare(args.audit, args.study, args.out, args.data_root)


if __name__ == "__main__":
    main()

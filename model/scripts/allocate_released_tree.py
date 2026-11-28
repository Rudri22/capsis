"""Combine the released request-level tree with the shared section allocator.

Inputs are explicit evidence snapshots, not raw registration exports. The tree
provides a decision-category preference; it does not predict a section CRN.
"""

import argparse
import copy
import hashlib
import json
import sys
from datetime import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_released_tree import ARTIFACT, recommend  # noqa: E402

from capsis_model.allocation import AllocationError  # noqa: E402
from capsis_model.allocation_plan import AllocationConfig, solve_snapshot  # noqa: E402


def _key(row):
    if not isinstance(row, dict):
        raise AllocationError("Each request must be an object")
    student, course = row.get("student"), row.get("course")
    if any(not isinstance(v, str) or not v.strip() for v in (student, course)):
        raise AllocationError("Each request needs a pseudonymous student and course")
    return student, course


def _approved_new_sections(payload, sections):
    """Check explicit staff confirmations before treating a new CRN as usable."""
    entries = payload.get("approved_new_sections", [])
    if not isinstance(entries, list):
        raise AllocationError("approved_new_sections must be a list")
    approved = {}
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("staff_approved") is not True:
            raise AllocationError("A new section requires explicit staff approval")
        required = ("crn", "course", "instructor", "days", "start_time", "end_time",
                    "room", "approval_reference")
        if any(not isinstance(entry.get(k), str) or not entry[k].strip() for k in required):
            raise AllocationError("Approved new section is missing staff-confirmed details")
        crn = entry["crn"]
        if crn in approved or crn not in sections or not crn.isdigit() or int(crn) <= 0:
            raise AllocationError("Approved new section must identify one unique existing CRN")
        resource = sections[crn]
        if resource.get("opening", False) or resource.get("balance_group") != entry["course"]:
            raise AllocationError("Approved section must be a confirmed resource in its course")
        capacity = entry.get("capacity")
        if type(capacity) is not int or capacity <= 0 or resource.get("capacity") != capacity:
            raise AllocationError("Approved capacity must match the section resource")
        try:
            start, end = time.fromisoformat(entry["start_time"]), time.fromisoformat(entry["end_time"])
            if start.tzinfo is not None or end.tzinfo is not None or start >= end:
                raise ValueError("invalid time interval")
        except ValueError as exc:
            raise AllocationError("Approved new section needs valid start and end times") from exc
        approved[crn] = entry
    return approved


def _preferences(roster):
    """Require explicit specific, any-section, or unknown preference evidence."""
    preferences = {}
    for row in roster:
        key = _key(row)
        if key in preferences:
            raise AllocationError("Duplicate student/course in request_roster")
        kind = row.get("preference_type")
        crn = row.get("requested_crn")
        if kind not in ("specific", "any_section", "unknown"):
            raise AllocationError("Each request needs an explicit preference_type")
        if kind == "specific":
            if not isinstance(crn, str) or not crn.isascii() or not crn.isdigit() or int(crn) <= 0:
                raise AllocationError("A specific preference needs a positive requested CRN string")
        elif crn is not None:
            raise AllocationError("Any-section and unknown preferences must not name a requested CRN")
        preferences[key] = {"preference_type": kind, "requested_crn": crn}
    return preferences


def allocate_tree_sections(payload, artifact, *, use_tree_preference=True,
                           allow_reconstructed=False):
    """Allocate feasible candidates, with the tree category as a late preference.

    Section resource IDs for existing sections are their exact CRNs. Opening
    requests remain pending until staff confirm the new section. This adapter
    does not certify the source evidence or independently estimate feasibility.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("snapshot"), dict):
        raise AllocationError("Expected an object with snapshot and feature_rows")
    snapshot = copy.deepcopy(payload["snapshot"])
    roster, feature_rows = snapshot.get("request_roster"), payload.get("feature_rows")
    if not isinstance(roster, list) or not isinstance(feature_rows, list):
        raise AllocationError("Explicit request_roster and feature_rows are required")
    preferences = _preferences(roster)
    if not isinstance(artifact, dict) or not isinstance(artifact.get("input_columns"), list):
        raise AllocationError("Invalid released tree artifact")
    predictions = {}
    for row in feature_rows:
        key = _key(row)
        if key in predictions:
            raise AllocationError("Duplicate student/course in feature_rows")
        features = row.get("features")
        if not isinstance(features, dict):
            raise AllocationError("Every request needs prepared feature values")
        missing = [c for c in artifact["input_columns"] if c not in features]
        if missing:
            raise AllocationError("Missing prepared columns: " + ", ".join(missing))
        predictions[key] = recommend(features, artifact)
    if set(predictions) != set(preferences):
        raise AllocationError("Feature rows must match the complete request roster")
    resources, candidates = snapshot.get("resources"), snapshot.get("candidates")
    if not isinstance(resources, list) or not isinstance(candidates, list):
        raise AllocationError("Expected explicit resources and candidate options")
    sections = {}
    for row in resources:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise AllocationError("Each resource needs a string id")
        if row["id"] in sections:
            raise AllocationError("Duplicate resource id")
        sections[row["id"]] = row
        if row.get("balance_group") is not None and not row.get("opening", False):
            if not row["id"].isdigit() or int(row["id"]) <= 0:
                raise AllocationError("Existing section resource IDs must be their positive CRNs")
    approved_new = _approved_new_sections(payload, sections)
    kinds = {}
    pending_option_ids = set()
    candidate_ids = set()
    for candidate in candidates:
        key = _key(candidate)
        if not isinstance(candidate.get("id"), str) or not candidate["id"].strip():
            raise AllocationError("Each candidate needs an id")
        if candidate["id"] in candidate_ids:
            raise AllocationError("Candidate IDs must be unique")
        candidate_ids.add(candidate["id"])
        if key not in predictions:
            raise AllocationError("Candidate must belong to the request roster")
        uses = candidate.get("resources")
        if not isinstance(uses, dict):
            raise AllocationError("Candidate resources must be an object")
        selected = [rid for rid in uses if rid in sections
                    and sections[rid].get("balance_group") == key[1]]
        if len(selected) != 1 or uses[selected[0]] != 1:
            raise AllocationError("Each candidate needs exactly one course section resource")
        preference = preferences[key]
        resource_id = selected[0]
        is_opening = bool(sections[resource_id].get("opening", False))
        is_requested = (preference["preference_type"] == "specific"
                        and not is_opening and resource_id == preference["requested_crn"])
        if "requested" in candidate and (not isinstance(candidate["requested"], bool)
                                           or candidate["requested"] != is_requested):
            raise AllocationError("Candidate requested flag conflicts with the recorded requested CRN")
        candidate["requested"] = is_requested
        if not isinstance(candidate.get("allowed"), bool):
            raise AllocationError("Candidate allowed must be true or false")
        section = sections[selected[0]]
        if section.get("opening", False) and candidate["requested"]:
            raise AllocationError("A proposed new section cannot be a known requested section")
        kind = ("new section" if section.get("opening", False) or selected[0] in approved_new else
                "requested section" if is_requested else
                "another section" if preference["preference_type"] == "specific" else
                "existing section; preference " + preference["preference_type"])
        kinds[candidate["id"]] = (kind, selected[0])
        if section.get("opening", False):
            # No time, teacher, room or CRN has been approved yet. Do not turn
            # a possible opening into an allocated seat or assert timetable fit.
            pending_option_ids.add(candidate["id"])
            continue
        # Denials are always reviewed and cannot create new placements. Other
        # feasible options remain eligible: access and balance precede the tree.
        if predictions[key] == "rejected" and not candidate.get("retains_existing", False):
            candidate["allowed"] = False
        candidate["category_preference"] = float(kind == predictions[key])
    conflicts = snapshot.get("conflicts")
    if not isinstance(conflicts, list) or any(
        not isinstance(pair, (list, tuple)) or len(pair) != 2
        or any(cid not in candidate_ids for cid in pair) for pair in conflicts
    ):
        raise AllocationError("Conflicts must name existing candidate IDs")
    snapshot["conflicts"] = [pair for pair in conflicts if not set(pair) & pending_option_ids]
    snapshot["candidates"] = [c for c in candidates if c["id"] not in pending_option_ids]
    snapshot["resources"] = [r for r in resources if not r.get("opening", False)]
    allocation = solve_snapshot(snapshot, AllocationConfig(
        objective_policy="course_access", allow_reconstructed_evidence=allow_reconstructed,
        use_category_preference=use_tree_preference,
    ))
    by_id = {c["id"]: c for c in candidates}
    placements = []
    for cid in allocation["selected_candidate_ids"]:
        row = by_id[cid]
        kind, resource_id = kinds[cid]
        tree = predictions[_key(row)]
        placements.append({
            "student": row["student"], "course": row["course"], "candidate_id": cid,
            "tree_recommendation": tree, "proposed_kind": kind,
            "section_crn": resource_id,
            "status": "proposed_for_staff_review",
            "staff_approval_reference": approved_new[resource_id]["approval_reference"]
            if resource_id in approved_new else None,
            "matches_tree_category": (None if kind.startswith("existing section; preference ")
                                      else kind == tree),
            "preference_type": preferences[_key(row)]["preference_type"],
            "requested_crn": preferences[_key(row)]["requested_crn"],
            "retains_existing": bool(row.get("retains_existing", False)),
        })
    tree_review = [{"student": s, "course": c, "reason": "tree_recommended_rejection"}
                   for (s, c), prediction in sorted(predictions.items())
                   if prediction == "rejected"]
    resolved_new = {(p["student"], p["course"]) for p in placements
                    if p["proposed_kind"] == "new section"}
    pending_new = [{
        "student": student, "course": course,
        "status": "pending_staff_review",
        "reason": "staff_confirmation_required" if not any(
            a["course"] == course for a in approved_new.values()
        ) else "no_feasible_approved_new_section",
        "required_details": ["staff_approval", "professor", "days_and_time", "room",
                             "capacity", "CRN", "student_timetable_check"],
    } for (student, course), prediction in sorted(predictions.items())
        if prediction == "new section" and (student, course) not in resolved_new]
    pending_courses = sorted({row["course"] for row in pending_new})
    pending_sections = [{
        "course": course,
        "status": "pending_staff_review",
        "requests_pending": sum(row["course"] == course for row in pending_new),
        "unapproved_section_options": sorted({
            kinds[c["id"]][1] for c in candidates
            if c["id"] in pending_option_ids and c["course"] == course
        }),
    } for course in pending_courses]
    return {
        "interpretation": "Conditional proposed allocation; evidence is supplied, not certified.",
        "tree_use": ("Tree category is a late preference after course access and balance."
                     if use_tree_preference else "Allocator baseline without tree category preference."),
        "tree_recommendations": [{"student": s, "course": c, "recommendation": prediction}
                                 for (s, c), prediction in sorted(predictions.items())],
        "proposed_placements": placements,
        "pending_new_section_requests": pending_new,
        "pending_new_sections": pending_sections,
        "tree_rejection_review": tree_review,
        "allocation": allocation,
    }


def _course_metrics(report, preferences):
    """Report proposed access, identifiable preferences and section fills."""
    rows = {}
    for (_student, course), preference in preferences.items():
        course_row = rows.setdefault(course, {
            "course": course, "requests": 0, "specific_crn_requests": 0,
            "any_section_requests": 0, "unknown_preference_requests": 0,
            "proposed_course_access": 0, "proposed_exact_requested": 0,
            "proposed_other_existing_section": 0, "proposed_new_section": 0,
            "proposed_any_section_accepted": 0, "proposed_unknown_preference": 0,
            "section_fills": [],
        })
        course_row["requests"] += 1
        counter = {"specific": "specific_crn_requests", "any_section": "any_section_requests",
                   "unknown": "unknown_preference_requests"}[preference["preference_type"]]
        course_row[counter] += 1
    for placement in report["proposed_placements"]:
        row = rows[placement["course"]]
        row["proposed_course_access"] += 1
        preference = preferences[(placement["student"], placement["course"])]
        if preference["preference_type"] == "specific":
            if placement["section_crn"] == preference["requested_crn"]:
                row["proposed_exact_requested"] += 1
            elif placement["proposed_kind"] != "new section":
                row["proposed_other_existing_section"] += 1
        elif preference["preference_type"] == "any_section":
            row["proposed_any_section_accepted"] += 1
        else:
            row["proposed_unknown_preference"] += 1
        if placement["proposed_kind"] == "new section":
            row["proposed_new_section"] += 1
    for balance in report["allocation"]["solver"].get("balance", []):
        if balance["course"] in rows:
            rows[balance["course"]]["section_fills"] = balance["sections"]
    return [rows[c] for c in sorted(rows)]


def compare_tree_to_baseline(payload, artifact, *, allow_reconstructed=False):
    """Same snapshot and denial-review gate; vary only the category preference."""
    term = payload["snapshot"].get("term_code")
    if not isinstance(term, str) or not term.strip():
        raise AllocationError("A semester term_code is required for course comparisons")
    preferences = _preferences(payload["snapshot"]["request_roster"])
    baseline = allocate_tree_sections(payload, artifact, use_tree_preference=False,
                                      allow_reconstructed=allow_reconstructed)
    tree = allocate_tree_sections(payload, artifact, use_tree_preference=True,
                                  allow_reconstructed=allow_reconstructed)
    return {
        "interpretation": ("Conditional proposed plans, not registrations. Both strategies use "
                           "the same tree-denial review gate and the same supplied facts; only the "
                           "tree-category preference differs."),
        "comparison_status": ("both_runs_proven_optimal" if all(
            r["allocation"]["solver"]["optimal"] for r in (baseline, tree))
                              else "partial_not_proven_optimal"),
        "evidence_status": payload["snapshot"]["evidence_status"],
        "evidence_reference": payload["snapshot"]["evidence_reference"],
        "term_code": term,
        "tree_assisted": {"courses": _course_metrics(tree, preferences), "details": tree},
        "allocator_baseline": {"courses": _course_metrics(baseline, preferences),
                               "details": baseline},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Private JSON snapshot and prepared feature rows")
    parser.add_argument("output", type=Path, help="New private JSON output file")
    parser.add_argument("--compare", action="store_true", help="Compare with the allocator baseline")
    parser.add_argument("--retrospective", action="store_true",
                        help="Explicitly allow a labeled reconstructed snapshot")
    args = parser.parse_args()
    raw = args.input.read_bytes()
    artifact_bytes = ARTIFACT.read_bytes()
    payload, artifact = json.loads(raw), json.loads(artifact_bytes)
    runner = compare_tree_to_baseline if args.compare else allocate_tree_sections
    report = runner(payload, artifact, allow_reconstructed=args.retrospective)
    if args.input.read_bytes() != raw or ARTIFACT.read_bytes() != artifact_bytes:
        raise AllocationError("Input or released tree changed during the run")
    report["input_sha256"] = hashlib.sha256(raw).hexdigest()
    report["released_tree_sha256"] = hashlib.sha256(artifact_bytes).hexdigest()
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, allow_nan=False)
        target.write("\n")


if __name__ == "__main__":
    main()


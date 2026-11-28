"""Combine the released request-level tree with the shared section allocator.

Inputs are explicit evidence snapshots, not raw registration exports. The tree
provides a decision-category preference; it does not predict a section CRN.
"""

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capsis_model.allocation import AllocationError  # noqa: E402
from capsis_model.allocation_plan import AllocationConfig, solve_snapshot  # noqa: E402
from run_released_tree import ARTIFACT, recommend  # noqa: E402


def _key(row):
    if not isinstance(row, dict):
        raise AllocationError("Each request must be an object")
    student, course = row.get("student"), row.get("course")
    if any(not isinstance(v, str) or not v.strip() for v in (student, course)):
        raise AllocationError("Each request needs a pseudonymous student and course")
    return student, course


def allocate_tree_sections(payload, artifact):
    """Allocate verified candidates that match the released tree's category.

    Section resource IDs for existing sections are their exact CRNs. Opening
    resources are section proposals and need not yet have a CRN. This adapter
    does not certify the source evidence or independently estimate feasibility.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("snapshot"), dict):
        raise AllocationError("Expected an object with snapshot and feature_rows")
    snapshot = copy.deepcopy(payload["snapshot"])
    roster, feature_rows = snapshot.get("request_roster"), payload.get("feature_rows")
    if not isinstance(roster, list) or not isinstance(feature_rows, list):
        raise AllocationError("Explicit request_roster and feature_rows are required")
    roster_keys = [_key(r) for r in roster]
    if len(roster_keys) != len(set(roster_keys)):
        raise AllocationError("Duplicate student/course in request_roster")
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
    if set(predictions) != set(roster_keys):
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
    kinds = {}
    for candidate in candidates:
        key = _key(candidate)
        if not isinstance(candidate.get("id"), str) or not candidate["id"].strip():
            raise AllocationError("Each candidate needs an id")
        if key not in predictions:
            raise AllocationError("Candidate must belong to the request roster")
        uses = candidate.get("resources")
        if not isinstance(uses, dict):
            raise AllocationError("Candidate resources must be an object")
        selected = [rid for rid in uses if rid in sections
                    and sections[rid].get("balance_group") == key[1]]
        if len(selected) != 1 or uses[selected[0]] != 1:
            raise AllocationError("Each candidate needs exactly one course section resource")
        if not isinstance(candidate.get("requested"), bool):
            raise AllocationError("Candidate requested must be true or false")
        if not isinstance(candidate.get("allowed"), bool):
            raise AllocationError("Candidate allowed must be true or false")
        section = sections[selected[0]]
        if section.get("opening", False) and candidate["requested"]:
            raise AllocationError("A proposed new section cannot be a known requested section")
        kind = ("new section" if section.get("opening", False) else
                "requested section" if candidate["requested"] else "another section")
        kinds[candidate["id"]] = (kind, selected[0])
        # Match the tree category, unless an existing seat must remain a valid
        # retention option. Never create an approval for a rejected prediction.
        # Original candidate restrictions remain in force.
        candidate["allowed"] = candidate["allowed"] and (
            kind == predictions[key] or candidate.get("retains_existing", False)
        )
        # Deterministic, bounded tie preference; caller scores are not tree scores.
        candidate["value"] = float(kind == predictions[key])
    allocation = solve_snapshot(snapshot, AllocationConfig(objective_policy="course_access"))
    by_id = {c["id"]: c for c in candidates}
    placements = []
    for cid in allocation["selected_candidate_ids"]:
        row = by_id[cid]
        kind, resource_id = kinds[cid]
        tree = predictions[_key(row)]
        placements.append({
            "student": row["student"], "course": row["course"], "candidate_id": cid,
            "tree_recommendation": tree, "proposed_kind": kind,
            "section_crn": None if kind == "new section" else resource_id,
            "new_section_proposal": resource_id if kind == "new section" else None,
            "matches_tree_category": kind == tree,
            "retains_existing": bool(row.get("retains_existing", False)),
        })
    tree_review = [{"student": s, "course": c, "reason": "tree_recommended_rejection"}
                   for (s, c), prediction in sorted(predictions.items())
                   if prediction == "rejected"]
    return {
        "interpretation": "Conditional proposed allocation; evidence is supplied, not certified.",
        "tree_use": "Candidates match the tree category except existing-seat retention; unavailable options go to staff review.",
        "tree_recommendations": [{"student": s, "course": c, "recommendation": prediction}
                                 for (s, c), prediction in sorted(predictions.items())],
        "proposed_placements": placements,
        "tree_rejection_review": tree_review,
        "allocation": allocation,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Private JSON snapshot and prepared feature rows")
    parser.add_argument("output", type=Path, help="New private JSON output file")
    args = parser.parse_args()
    raw = args.input.read_bytes()
    artifact_bytes = ARTIFACT.read_bytes()
    report = allocate_tree_sections(json.loads(raw), json.loads(artifact_bytes))
    if args.input.read_bytes() != raw or ARTIFACT.read_bytes() != artifact_bytes:
        raise AllocationError("Input or released tree changed during the run")
    report["input_sha256"] = hashlib.sha256(raw).hexdigest()
    report["released_tree_sha256"] = hashlib.sha256(artifact_bytes).hexdigest()
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, allow_nan=False)
        target.write("\n")


if __name__ == "__main__":
    main()


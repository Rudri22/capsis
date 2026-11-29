"""Explicit fact-snapshot adapter for allocation experiments, not classifier output."""

import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass, replace
from importlib.metadata import version
from pathlib import Path
from time import monotonic

from .allocation import (
    AllocationError,
    AllocationTimeout,
    Candidate,
    Resource,
    SeniorSeatPreference,
    allocate,
)


@dataclass(frozen=True)
class AllocationConfig:
    objective_policy: str = "course_access"
    balance_tolerance_pp: float = 0
    time_limit: float = 60
    allow_reconstructed_evidence: bool = False
    use_category_preference: bool = False


def _review_roster(snapshot, candidate_requests):
    if "request_roster" not in snapshot:
        return candidate_requests, "candidate_requests"
    roster = snapshot["request_roster"]
    if not isinstance(roster, list):
        raise AllocationError("request_roster must be a list of student/course rows")
    requests = set()
    for row in roster:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(key), str) or not row[key].strip()
            for key in ("student", "course")
        ):
            raise AllocationError("Each request_roster row needs a student and course")
        requests.add((row["student"], row["course"]))
    if candidate_requests - requests:
        raise AllocationError("request_roster must include every candidate request")
    return requests, "supplied_roster"


def _department_benchmark(snapshot, resources, mixed, held_options):
    reference = snapshot.get("department_reference")
    if "department_final_enrollments" in snapshot:
        if not mixed or "department_section_grants" in snapshot:
            raise AllocationError("Mixed benchmarks use department final enrollments only")
        enrollment = snapshot["department_final_enrollments"]
        sections = {key: resource for key, resource in resources.items()
                    if resource.balance_group is not None}
        if not isinstance(enrollment, dict) or enrollment.keys() != sections.keys():
            raise AllocationError("Department final enrollments must cover every offered section")
        grants = {}
        by_course = Counter()
        for key, resource in sections.items():
            final = enrollment[key]
            if type(final) is not int or final < resource.occupied:
                raise AllocationError("Department final enrollment cannot be below fixed background occupancy")
            grants[key] = final - resource.occupied
            by_course[resource.balance_group] += grants[key]
        if Counter(course for _, course in held_options) - by_course:
            raise AllocationError("Department final enrollments must account for all existing holdings")
    elif "department_section_grants" in snapshot:
        grants = snapshot["department_section_grants"]
        if mixed or not isinstance(grants, dict):
            raise AllocationError("Use department final enrollments for mixed requests and grants for new requests")
    else:
        return None, None
    if not isinstance(reference, str) or not reference.strip():
        raise AllocationError("Supply the source reference for the department benchmark")
    return grants, reference


def solve_snapshot(snapshot, config=None):
    """Check the input contract; evidence is supplied, not certified by this parser."""
    config = config or AllocationConfig()
    if snapshot.get("schema_version") != 1:
        raise AllocationError("Expected allocation snapshot schema_version 1")
    evidence = snapshot.get("evidence_status")
    if type(config.allow_reconstructed_evidence) is not bool:
        raise AllocationError("allow_reconstructed_evidence must be a boolean")
    accepted = ("synthetic", "verified_request_time")
    if evidence not in accepted and not (
        evidence == "reconstructed" and config.allow_reconstructed_evidence
    ):
        raise AllocationError("Unknown/reconstructed evidence is pending; use a verified snapshot")
    if (
        not isinstance(snapshot.get("evidence_reference"), str)
        or not snapshot["evidence_reference"].strip()
    ):
        raise AllocationError("An evidence_reference is required")
    if snapshot.get("complete_section_inventory") is not True:
        raise AllocationError("A complete offered-section inventory is required")
    kind = snapshot.get("request_kind")
    if kind not in ("new_course", "mixed_existing_sections"):
        raise AllocationError(
            "Expected new_course or mixed_existing_sections requests"
        )
    mixed = kind == "mixed_existing_sections"
    if mixed and config.objective_policy != "course_access":
        raise AllocationError("Mixed requests require course_access")
    e4_allowance = snapshot.get("e4_balance_allowance_pp")
    if "e4_balance_allowance_pp" in snapshot and (
        type(e4_allowance) not in (int, float) or not 0 <= e4_allowance <= 2
    ):
        raise AllocationError("E4 balance allowance must be between 0 and 2 percentage points")
    if not isinstance(snapshot.get("conflicts"), list) or not isinstance(
        snapshot.get("expansion_limits"), dict
    ):
        raise AllocationError("Explicit conflicts and expansion_limits are required, even if empty")
    resources = {}
    for row in snapshot["resources"]:
        data = dict(row)
        key = data.pop("id")
        if not isinstance(key, str) or not key or key in resources:
            raise AllocationError("Resource IDs must be unique nonempty strings")
        # No defaults for facts that determine the research balance calculation.
        if data.get("balance_group") is not None and not {"occupied", "capacity"} <= data.keys():
            raise AllocationError("Each offered section needs fixed occupancy and capacity facts")
        if "extra_limit" not in data:
            raise AllocationError(
                "Each resource needs an explicit authorized extra_limit, including zero"
            )
        if mixed and (data.get("opening", False) or "occupied" not in data):
            raise AllocationError("Mixed requests require starting occupancy and existing resources")
        if mixed and (
            type(data["occupied"]) is not int or data["occupied"] < 0
            or type(data.get("remaining")) not in (int, float)
            or not math.isfinite(data["remaining"]) or data["remaining"] < 0
        ):
            raise AllocationError("Mixed requests require valid starting occupancy and remaining seats")
        if data["extra_limit"] and not data.get("opening", False):
            if (
                data.get("balance_group") is None
                or data.get("expansion_group") != data["balance_group"]
            ):
                raise AllocationError("Extra seats need a shared per-course expansion budget")
            if data.get("extra_unit", 1) != 1:
                raise AllocationError("Per-course extra-seat budgets count individual seats")
        resources[key] = Resource(**data)
    candidates = []
    identifiers = []
    held_options = {}
    enrolled_requests = set()
    for row in snapshot["candidates"]:
        for flag in ("eligibility_verified", "timetable_verified"):
            assessed = flag.replace("_verified", "_assessed_in_reconstruction")
            reconstruction_assessed = (
                evidence == "reconstructed"
                and row.get(flag) is None
                and row.get(assessed) is True
            )
            if row.get(flag) is not True and not reconstruction_assessed:
                raise AllocationError(f"Candidate evidence is pending: {flag}")
        if any(
            not isinstance(row.get(k), str) or not row[k].strip()
            for k in ("id", "student", "course")
        ):
            raise AllocationError(
                "Candidate, pseudonymous student and course identifiers are required"
            )
        if row["id"] in identifiers:
            raise AllocationError("Candidate IDs must be unique")
        enrolled_flag = row.get("not_already_enrolled")
        if enrolled_flag is not True and (not mixed or enrolled_flag is not False):
            raise AllocationError("Candidate evidence is pending: not_already_enrolled")
        request = (row["student"], row["course"])
        if enrolled_flag is False:
            enrolled_requests.add(request)
        retains = row.get("retains_existing", False)
        if type(retains) is not bool or (retains and (not mixed or enrolled_flag is not False)):
            raise AllocationError("Only an existing course request can retain a seat")
        if not {"priority", "requested", "allowed", "resources", "value"} <= row.keys():
            raise AllocationError(
                "Explicit priority, requested, allowed, resources and score facts are required"
            )
        section_use = [
            (resources[key].balance_group, amount)
            for key, amount in row["resources"].items()
            if key in resources and resources[key].balance_group is not None and amount
        ]
        if section_use != [(row["course"], 1)]:
            raise AllocationError(
                "Each candidate must consume exactly one seat in one section of that course"
            )
        if retains:
            if (
                request in held_options or row["allowed"] is not True
                or any(type(amount) is not int or amount != 1
                       for amount in row["resources"].values())
                or set(row["resources"]) - resources.keys()
            ):
                raise AllocationError("Each existing holding requires one allowed retention option")
            held_options[request] = row
        candidates.append(
            Candidate(
                request=request,
                resources=row["resources"],
                priority=row["priority"],
                value=row["value"],
                requested=row["requested"],
                allowed=row["allowed"],
                disruption=row.get("disruption", 0),
                major=row.get("major"),
                allowed_majors=() if retains else row.get("allowed_majors", ()),
                major_exception_approved=row.get("major_exception_approved", False),
                senior_access=enrolled_flag is True and row.get("verified_class_level") == "E4",
                category_preference=row.get("category_preference", 0),
            )
        )
        identifiers.append(row["id"])
    candidate_requests = {candidate.request for candidate in candidates}
    if mixed:
        if enrolled_requests != held_options.keys() or any(
            row["not_already_enrolled"] and candidate.request in held_options
            for row, candidate in zip(snapshot["candidates"], candidates, strict=True)
        ):
            raise AllocationError("Existing requests need exactly one retention option and consistent flags")
        # Holdings participate in the optimization. Remove them from the background
        # once, then require a keep-or-move choice that restores their course access.
        released = Counter(key for row in held_options.values() for key in row["resources"])
        for key, seats in released.items():
            resource = resources[key]
            if resource.occupied < seats:
                raise AllocationError("Starting occupancy must include every retained seat")
            resources[key] = replace(
                resource, occupied=resource.occupied - seats, remaining=resource.remaining + seats
            )
    review_requests, review_coverage = _review_roster(snapshot, candidate_requests)
    # Conflicts name candidate IDs so row reordering cannot silently change them.
    index = {key: i for i, key in enumerate(identifiers)}
    try:
        conflicts = [(index[a], index[b]) for a, b in snapshot["conflicts"]]
    except (KeyError, ValueError) as exc:
        raise AllocationError("Conflict pairs must name existing candidate IDs") from exc
    benchmark, reference = _department_benchmark(snapshot, resources, mixed, held_options)
    options = dict(
        conflicts=conflicts,
        expansion_limits=snapshot["expansion_limits"],
        objective_policy=config.objective_policy,
        balance_tolerance_pp=config.balance_tolerance_pp,
        department_section_grants=benchmark,
        required_requests=held_options,
        use_category_preference=config.use_category_preference,
    )
    start = monotonic()
    result = allocate(
        candidates, resources, **options, time_limit=config.time_limit,
        senior_preference=SeniorSeatPreference() if e4_allowance is not None else None,
    )
    e4_report = {}
    if e4_allowance is not None:
        baseline = Counter(candidates[i].request[1] for i in result.chosen)
        baseline_e4 = Counter(candidates[i].request[1] for i in result.chosen
                              if candidates[i].senior_access)
        available = {c.request for c in candidates if c.senior_access}
        remaining = config.time_limit - (monotonic() - start)
        status = "strict_plan"
        if e4_allowance and result.optimal and sum(baseline_e4.values()) < len(available) and remaining >= 0.001:
            try:
                trial = allocate(
                    candidates, resources, **options, time_limit=remaining,
                    senior_preference=SeniorSeatPreference(e4_allowance, dict(baseline_e4), dict(baseline)),
                )
            except AllocationTimeout:
                trial = None
            if trial is not None and trial.optimal:
                result = trial
                status = "allowance_evaluated"
            else:
                status = "strict_plan_after_timeout"
        chosen_e4 = Counter(candidates[i].request[1] for i in result.chosen
                            if candidates[i].senior_access)
        e4_report = {"e4_preference": {
            "status": status,
            "max_gap_increase_pp": e4_allowance,
            "strict_plan_e4_access": dict(baseline_e4),
            "selected_e4_access": dict(chosen_e4),
        }}
    proposed_requests = {candidates[i].request for i in result.chosen}
    review_queue = [
        {
            "student": student,
            "course": course,
            "decision_action": "human_intervention",
            "status": "pending_department_review",
            "reason": "no_placement_proposed"
            if (student, course) in candidate_requests else "no_candidate_supplied",
        }
        for student, course in sorted(review_requests - proposed_requests)
    ]
    return {
        "schema_version": 1,
        "input_evidence_status": evidence,
        "evidence_reference": snapshot["evidence_reference"],
        "interpretation": ("synthetic experiment" if evidence == "synthetic" else
                           "retrospective reconstruction; not verified request-time evidence"
                           if evidence == "reconstructed" else
                           "conditional on the supplied evidence; parser does not certify it"),
        "configuration": asdict(config),
        "new_course_access_count": len(proposed_requests - held_options.keys()),
        "selected_candidate_ids": [identifiers[i] for i in result.chosen],
        "department_review": {"coverage": review_coverage, "requests": review_queue},
        "additions": result.additions,
        "department_reference": reference,
        "solver": result.diagnostics,
        **e4_report,
        **({"preserved_existing_access_count": len(held_options)} if mixed else {}),
    }


def run_snapshot(facts, out, config=None):
    source, destination = Path(facts), Path(out)
    if destination.exists():
        raise AllocationError("Output directory already exists; choose a fresh run directory")
    raw = source.read_bytes()
    result = solve_snapshot(json.loads(raw), config)
    if source.read_bytes() != raw:
        raise AllocationError("Input changed during the run; results were not saved")
    encoded = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode()
    manifest = {
        "input_sha256_before": hashlib.sha256(raw).hexdigest(),
        "input_sha256_after": hashlib.sha256(source.read_bytes()).hexdigest(),
        "results_sha256": hashlib.sha256(encoded).hexdigest(),
        "configuration": result["configuration"],
        "versions": {name: version(name) for name in ("numpy", "scipy")},
        "source_sha256": {
            Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest()
            for p in (__file__, allocate.__code__.co_filename)
        },
    }
    if manifest["input_sha256_before"] != manifest["input_sha256_after"]:
        raise AllocationError("Input changed during the run; results were not saved")
    destination.mkdir(parents=True)
    (destination / "results.json").write_bytes(encoded)
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return result



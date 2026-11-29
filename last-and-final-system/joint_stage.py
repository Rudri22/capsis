"""Apply the PR #53 optimizer after the tree; never invent new-section details.

Input options must already have undergone the term-aware feasibility check.
Resources are the PR #53 engine's explicit seat and room resources.
"""
import sys
from pathlib import Path
from dataclasses import replace

sys.path.insert(0, str(Path(__file__).resolve().parent / "pr53" / "web"))
from capsis_allocation import Candidate, Resource, allocate
import capsis_allocation
from priority_context import priority_context, priority_score

if Path(capsis_allocation.__file__).resolve().parent != (Path(__file__).resolve().parent / "pr53" / "web" / "capsis_allocation"):
    raise ImportError("The joint stage requires the pinned PR #53 allocation engine")


def propose(term_code, requests, options, resources, *, resource_term_code, historical_course_limits=None):
    if term_code is None or not str(term_code).strip():
        raise ValueError("A semester code is required")
    if resource_term_code is None or str(resource_term_code) != str(term_code):
        raise ValueError("Resource inventory must explicitly match the request semester")
    if not all(isinstance(v, Resource) for v in resources.values()):
        raise ValueError("Resource facts must be PR #53 Resource objects")
    if any(v.extra_limit for v in resources.values()):
        raise ValueError("Capacity expansion needs explicit staff approval before allocation")
    request_map = {r["request_id"]: r for r in requests}
    if len(request_map) != len(requests):
        raise ValueError("Duplicate request IDs")
    for row in [*requests, *options]:
        if str(row.get("term_code")) != str(term_code):
            raise ValueError("All requests and options must belong to the declared semester")
    candidates, source_options, review = [], [], {}
    for r in requests:
        if r["prediction"] == "new section":
            review[r["request_id"]] = "New section recommended; staff must confirm details."
        elif r["prediction"] == "rejected":
            review[r["request_id"]] = "Rejection prediction requires staff review."
        elif r["prediction"] not in ("requested section", "another section"):
            raise ValueError("Unrecognized tree decision")
    for o in options:
        rid = o["request_id"]
        if rid not in request_map:
            raise ValueError("Option has no matching request")
        r = request_map[rid]
        if rid in review:
            continue
        if type(o["hard_failure"]) is not bool:
            raise ValueError("Each option needs an explicit feasibility result")
        if o["hard_failure"]:
            continue
        requested = str(o["crn"]) == str(r["requested_crn"])
        if requested != (r["prediction"] == "requested section"):
            continue
        if o.get("resource_evidence_missing"):
            continue
        if not o.get("section_resource") or not o.get("room_resources"):
            raise ValueError("Each option needs explicit section and room resources")
        resource_keys = [o["section_resource"], *o["room_resources"]]
        if len(set(resource_keys)) != len(resource_keys) or any(k not in resources for k in resource_keys):
            raise ValueError("Invalid section or room resource")
        context = priority_context(semester_type=r["semester_type"], class_level=r["class_level"],
                                   technical_elective=r["technical_elective"], clash=o["clash"])
        priority = priority_score(context, len(requests))
        if priority is None:
            review[rid] = "Semester, class level, or clash status needs review."
            continue
        candidates.append(Candidate(request=rid, resources={k: 1 for k in resource_keys},
                                    priority=priority, value=0.0))
        source_options.append(o)
    # If one option for a request lacks priority evidence, no option for that
    # request is automatically chosen until staff resolve the missing fact.
    filtered = [(c, o) for c, o in zip(candidates, source_options) if c.request not in review]
    candidates = [c for c, _ in filtered]
    source_options = [o for _, o in filtered]
    result = allocate(candidates, resources)
    chosen = [source_options[i] for i in result.chosen]
    selected = {o["request_id"] for o in chosen}
    for r in requests:
        rid = r["request_id"]
        if rid not in selected and rid not in review:
            review[rid] = "No proposed section under the supplied constraints; review seat capacity and alternatives."
    # A same-priority contest for a limited resource is surfaced to staff rather
    # than presenting stable input order as an academic tie-break.
    tie_reviews = []
    for key, resource in resources.items():
        by_priority = {}
        for c, o in zip(candidates, source_options):
            if key in c.resources:
                by_priority.setdefault(c.priority, set()).add(c.request)
        for priority, ids in by_priority.items():
            if len(ids) > resource.remaining and any(rid in selected for rid in ids) and any(rid not in selected for rid in ids):
                tie_reviews.append({"resource": key, "priority": priority,
                                    "request_ids": sorted(ids), "reason": "Staff review of same-priority competition"})
    tied_ids = {rid for tie in tie_reviews for rid in tie["request_ids"]}
    pending_tie_proposals = [o for o in chosen if o["request_id"] in tied_ids]
    chosen = [o for o in chosen if o["request_id"] not in tied_ids]
    for rid in tied_ids:
        review[rid] = "Same-priority competition: staff must decide before allocation."
    expansion_scenario = None
    if historical_course_limits is not None:
        limits = {str(k): int(v) for k, v in historical_course_limits.items() if int(v) > 0}
        scenario_resources = {}
        for key, resource in resources.items():
            course = resource.balance_group
            if (str(key).startswith('section:') and course in limits and
                    resource.capacity is not None and resource.occupied <= resource.capacity):
                scenario_resources[key] = replace(resource, extra_limit=limits[course], expansion_group=course)
            else:
                scenario_resources[key] = resource
        planned = allocate(candidates, scenario_resources, expansion_limits=limits)
        expansion_scenario = {
            'staff_approval_required': True,
            'basis': 'Retrospective course-level historical over-capacity used as a scenario limit, not an authorization.',
            'proposals': [source_options[i] for i in planned.chosen],
            'additional_seats_by_section': planned.additions,
            'optimizer_diagnostics': planned.diagnostics,
        }
    return {"proposals": chosen, "pending_tie_proposals": pending_tie_proposals,
            "staff_review": review, "priority_ties": tie_reviews,
            "rerun_after_tie_decision": bool(tie_reviews),
            "historical_expansion_scenario": expansion_scenario,
            "optimizer_diagnostics": result.diagnostics}

"""Apply the PR #53 optimizer after the tree; never invent new-section details.

Input options must already have undergone the term-aware feasibility check.
Resources are the PR #53 engine's explicit seat and room resources.
"""
import sys
from pathlib import Path
from dataclasses import replace
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent / "pr53" / "web"))
from capsis_allocation import Candidate, Resource, allocate
import capsis_allocation
from priority_context import priority_context, priority_score
from advisory_clashes import prepare as prepare_advisory, adjacency, effective_priority, public_result


def _submission_time(value):
    if not value or not isinstance(value,str):
        return None
    try:
        dt=datetime.fromisoformat(value.strip().replace('Z','+00:00'))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


def _allocate_first_come(candidates, resources, timestamps, expansion_limits=None, *, balance_first=False):
    """Apply first-come lexicographically after PR #53's access and priority objectives.

    Each lock is accepted only if an optimal solution still attains the original
    placement and priority totals. Missing/equal times are not ordered here.
    """
    if balance_first:
        result=allocate(candidates,resources,expansion_limits=expansion_limits,
                        stable_order=False,balance_before_score=True)
        return result, bool(result.optimal)
    result=allocate(candidates,resources,expansion_limits=expansion_limits,stable_order=False)
    if not candidates:
        return result, bool(result.optimal)
    if not _priority_proven(result):
        return result, False
    requests={c.request for c in candidates}; n=len(requests); multiplier=n+1
    target_count=len(result.chosen)
    target_priority=sum(candidates[i].priority for i in result.chosen)
    counts={}
    for rid in requests:
        stamp=timestamps[rid]
        if stamp is not None:counts[stamp]=counts.get(stamp,0)+1
    ordered=sorted((timestamps[rid],rid) for rid in requests
                   if timestamps[rid] is not None and counts[timestamps[rid]]==1)
    forced=set();current=result
    # These probes establish which students can be prioritized without changing
    # the maximum placement or priority totals. Balancing is refined afterwards.
    probe_resources={k:replace(v,balance_group=None) for k,v in resources.items()}
    for _,rid in ordered:
        if len(forced)>=target_count:break
        selected={candidates[i].request for i in current.chosen}
        if rid in selected:
            forced.add(rid);continue
        targets=forced|{rid}
        adjusted=[replace(c,priority=c.priority*multiplier+(1 if c.request in targets else 0))
                  for c in candidates]
        trial=allocate(adjusted,probe_resources,expansion_limits=expansion_limits,stable_order=False)
        if not _priority_proven(trial):return result,False
        picked={candidates[i].request for i in trial.chosen}
        original_priority=sum(candidates[i].priority for i in trial.chosen)
        if len(trial.chosen)==target_count and original_priority==target_priority and targets<=picked:
            forced=targets;current=trial
    if forced:
        adjusted=[replace(c,priority=c.priority*multiplier+(1 if c.request in forced else 0)) for c in candidates]
        refined=allocate(adjusted,resources,expansion_limits=expansion_limits,stable_order=False)
        picked={candidates[i].request for i in refined.chosen}
        original_priority=sum(candidates[i].priority for i in refined.chosen)
        if not _priority_proven(refined) or len(refined.chosen)!=target_count or original_priority!=target_priority or not forced<=picked:
            return result,False
        current=refined
    objectives=dict(current.objective_values)
    if 'priority' in objectives:objectives['priority']=target_priority
    return replace(current,objective_values=objectives),True


def _priority_proven(result):
    """Placement count and priority can be proven even if later balance timed out."""
    return bool(result.optimal or {'placements','priority'} <= set(result.completed_objectives))

if Path(capsis_allocation.__file__).resolve().parent != (Path(__file__).resolve().parent / "pr53" / "web" / "capsis_allocation"):
    raise ImportError("The joint stage requires the pinned PR #53 allocation engine")


def propose(term_code, requests, options, resources, *, resource_term_code, historical_course_limits=None, approved_section_expansions=None, manual_choices=None, proposal_conflicts=(), use_tree_decisions=True, review_holds=None, section_course_groups=None,fixed_proposals=(), allocation_policy="legacy-requested-first"):
    """Propose under the selected tree policy by default.

    ``use_tree_decisions=False`` is an explicit research ablation: every checked
    feasible option enters the main pool, with known requested sections preferred
    after access, academic/clash priority and submission order. Independent checks
    remain active. ``review_holds`` makes externally supplied review holds explicit;
    experiments can retain tree-origin holds to isolate section routing alone.
    Neither option changes the selected system's default policy.

    The website explicitly selects ``course-balance-preference-v1``: all checked
    sections participate for requested/another-section tree routes, occupancy
    balance precedes requested-section preference, and timestamps break remaining
    preference ties. Recorded academic priority and safety checks remain active.
    """
    if type(use_tree_decisions) is not bool:
        raise ValueError('Tree decision policy must be explicit')
    if allocation_policy not in {"legacy-requested-first", "course-balance-preference-v1"}:
        raise ValueError('Unknown allocation priority policy')
    balance_first = allocation_policy == "course-balance-preference-v1"
    if term_code is None or not str(term_code).strip():
        raise ValueError("A semester code is required")
    if resource_term_code is None or str(resource_term_code) != str(term_code):
        raise ValueError("Resource inventory must explicitly match the request semester")
    if not all(isinstance(v, Resource) for v in resources.values()):
        raise ValueError("Resource facts must be PR #53 Resource objects")
    if any(v.extra_limit for v in resources.values()):
        raise ValueError("Capacity expansion needs explicit staff approval before allocation")
    resources = dict(resources)
    for key, total_extra in (approved_section_expansions or {}).items():
        if key not in resources or not str(key).startswith('section:'):
            raise ValueError('Approved expansion must identify an existing section')
        resource = resources[key]
        if type(total_extra) is not int or total_extra < 0 or resource.capacity is None:
            raise ValueError('Approved section expansion must be a nonnegative integer with known capacity')
        already_extra = max(0, int(resource.occupied - resource.capacity))
        resources[key] = replace(resource, extra_limit=max(0, total_extra - already_extra))
    request_map = {r["request_id"]: r for r in requests}
    review_holds = dict(review_holds or {})
    if set(review_holds) - set(request_map) or any(not isinstance(v, str) or not v.strip() for v in review_holds.values()):
        raise ValueError('Review holds need known requests and explicit reasons')
    manual_choices = dict(manual_choices or {})
    if set(manual_choices) - set(request_map):
        raise ValueError('Manual choice references an unknown request')
    if len(request_map) != len(requests):
        raise ValueError("Duplicate request IDs")
    for row in [*requests, *options]:
        if str(row.get("term_code")) != str(term_code):
            raise ValueError("All requests and options must belong to the declared semester")
    timestamps={rid:_submission_time(r.get('submitted_at')) for rid,r in request_map.items()}
    ordered=sorted({t for t in timestamps.values() if t is not None})
    first_score={t:1-(i/(len(ordered)+1)) for i,t in enumerate(ordered)}
    candidates, source_options, primary_flags, review, requested_section_in_timetable = [], [], [], {}, {}
    lab_requested_ties = set()
    only_requested_option = set()
    only_listed_requested_option = set()
    for r in requests:
        if r.get('prediction') != 'another section':
            continue
        rid=r['request_id']; requested={str(x) for x in r.get('requested_crns',[]) if x}
        if not requested and r.get('requested_crn'):requested={str(r['requested_crn'])}
        opts=[o for o in options if o['request_id']==rid and not o.get('hard_failure') and
              not o.get('resource_evidence_missing') and o.get('section_resource') in resources]
        all_options=[o for o in options if o['request_id']==rid]
        if requested and all_options and not any(str(o['crn']) not in requested for o in all_options):
            only_listed_requested_option.add(rid)
        # Determine sole feasibility before the primary pool applies priority.
        # A failed or resource-infeasible alternative must not hide the requested
        # candidate and leave a lower-priority student as the only primary choice.
        feasible=[]
        for o in opts:
            keys=[o.get('section_resource'), *o.get('room_resources', [])]
            if (o.get('room_resources') and all(k in resources for k in keys) and
                    all(resources[k].remaining + resources[k].extra_limit * resources[k].extra_unit >= 1
                        for k in keys)):
                feasible.append(o)
        if requested and feasible and all(str(o['crn']) in requested for o in feasible):
            only_requested_option.add(rid)
        if not r.get('is_lab'):
            continue
        def occupancy(o):
            resource=resources[o['section_resource']]
            return resource.occupied/resource.capacity if resource.capacity else None
        requested_rates=[occupancy(o) for o in opts if str(o['crn']) in requested and occupancy(o) is not None]
        other_rates=[occupancy(o) for o in opts if str(o['crn']) not in requested and occupancy(o) is not None]
        if requested_rates and (not other_rates or min(requested_rates)<=min(other_rates)):
            lab_requested_ties.add(rid)
    for r in requests:
        if r['request_id'] in manual_choices:
            continue
        if r.get('already_registered_crn'):
            requested_section_in_timetable[r['request_id']]=str(r['already_registered_crn'])
            review[r['request_id']]='Requested section appears in supplied timetable; verify timing and whether the request still needs placement.'
        elif r['request_id'] in review_holds:
            review[r['request_id']] = review_holds[r['request_id']]
        elif use_tree_decisions and r["prediction"] == "new section":
            review[r["request_id"]] = "New section recommended; staff must confirm details."
        elif use_tree_decisions and r["prediction"] == "rejected":
            review[r["request_id"]] = "Rejection prediction requires staff review."
        elif (use_tree_decisions and r['prediction'] == 'another section' and not r.get('any_section') and
              not r.get('requested_crn') and not any(r.get('requested_crns', []))):
            review[r['request_id']] = 'Requested section unknown; cannot identify another section.'
        elif use_tree_decisions and r["prediction"] not in ("requested section", "another section"):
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
        requested_set={str(x) for x in r.get('requested_crns',[]) if x}
        if not requested_set and r.get('requested_crn'):
            requested_set={str(r['requested_crn'])}
        requested = bool(r.get('any_section')) or str(o['crn']) in requested_set
        primary = True
        if rid in manual_choices:
            choice = manual_choices[rid]
            if choice is not None and str(o['crn']) != str(choice):
                continue
        elif use_tree_decisions and not r.get('any_section') and requested != (r["prediction"] == "requested section"):
            primary = requested and (rid in lab_requested_ties or rid in only_requested_option)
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
        if priority is None and rid in manual_choices:
            priority = 0  # Explicit user instruction; unknown facts remain visible in checks.
        elif priority is None:
            review[rid] = "Semester, class level, or clash status needs review."
            continue
        # Once maximum placements and priority are fixed, avoid departures from
        # the tree/preferred lab path unless they are needed for that outcome.
        # One primary choice outweighs the sum of all submission score terms.
        if balance_first:
            primary = True
        preferred = requested if balance_first else primary if use_tree_decisions else requested
        score=first_score.get(timestamps[rid],0.0)+(len(requests)+1 if preferred else 0)
        if not balance_first and rid in lab_requested_ties and requested:score+=0.001
        candidates.append(Candidate(request=rid, resources={k: 1 for k in resource_keys},
                                    priority=priority, value=score))
        source_options.append(dict(o, tree_category_departure=(use_tree_decisions and not r.get('any_section') and requested != (r['prediction']=='requested section'))))
        primary_flags.append(primary)
    # If one option for a request lacks priority evidence, no option for that
    # request is automatically chosen until staff resolve the missing fact.
    filtered = [(c, o, p) for c, o, p in zip(candidates, source_options, primary_flags) if c.request not in review]
    candidates = [c for c, _, _ in filtered]
    source_options = [o for _, o, _ in filtered]
    primary_flags = [p for _, _, p in filtered]
    if manual_choices:
        # User-confirmed individual choices take precedence over ordinary priority,
        # while the PR #53 engine still enforces all supplied resource constraints.
        bonus = (len(requests)+1) ** 4
        candidates = [replace(c, priority=c.priority+bonus) if c.request in manual_choices else c for c in candidates]
    primary_indices=[i for i,p in enumerate(primary_flags) if p]
    primary_candidates=[candidates[i] for i in primary_indices]
    primary_options=[source_options[i] for i in primary_indices]
    pc,pr,pl,primary_advisory=prepare_advisory(primary_candidates,primary_options,resources,proposal_conflicts,fixed_proposals=fixed_proposals)
    fc,fr,fl,fallback_advisory=prepare_advisory(candidates,source_options,resources,proposal_conflicts,fixed_proposals=fixed_proposals)
    primary_result = allocate(pc, pr, expansion_limits=pl, stable_order=False,
                              balance_before_score=balance_first,
                              time_limit=90 if balance_first else 15)
    fallback_probe = primary_result if balance_first else allocate(fc, fr, expansion_limits=fl, stable_order=False)
    fallback_diagnostics = fallback_probe.diagnostics
    using_fallback = bool(_priority_proven(fallback_probe) and _priority_proven(primary_result) and
                          len(fallback_probe.chosen)>len(primary_result.chosen))
    if balance_first:
        result = primary_result
        first_come_verified = bool(result.optimal or "score" in result.completed_objectives)
        main_advisory = primary_advisory
    elif using_fallback:
        result, first_come_verified = _allocate_first_come(fc, fr, timestamps, expansion_limits=fl, balance_first=balance_first)
        main_advisory=fallback_advisory
    else:
        result, first_come_verified = _allocate_first_come(pc, pr, timestamps, expansion_limits=pl, balance_first=balance_first)
        result=replace(result,chosen=tuple(primary_indices[i] for i in result.chosen))
        main_advisory=primary_advisory
    result=public_result(result)
    chosen = [source_options[i] for i in result.chosen]
    selected = {o["request_id"] for o in chosen}
    if set(manual_choices) - selected:
        raise ValueError('Some user choices cannot be placed together under supplied constraints: '+', '.join(sorted(set(manual_choices)-selected)))
    for r in requests:
        rid = r["request_id"]
        if rid not in selected and rid not in review:
            review[rid] = "No proposed section under the supplied constraints; review seat capacity and alternatives."
    # A same-priority contest for a limited resource is surfaced to staff rather
    # than presenting stable input order as an academic tie-break.
    tie_reviews = []
    conflict_graph=adjacency(source_options,proposal_conflicts)
    for key, resource in resources.items():
        by_priority = {}
        active=range(len(candidates)) if using_fallback else primary_indices
        for i in active:
            c,o=candidates[i],source_options[i]
            if key in c.resources:
                priority=effective_priority(i,candidates,source_options,conflict_graph,result.chosen)
                by_priority.setdefault(priority, set()).add(c.request)
        for priority, ids in by_priority.items():
            times=[timestamps[rid] for rid in ids]
            unresolved_order=(not first_come_verified or any(t is None for t in times) or len(set(times))<len(times))
            if unresolved_order and len(ids) > resource.remaining + resource.extra_limit and any(rid in selected for rid in ids) and any(rid not in selected for rid in ids):
                tie_reviews.append({"resource": key, "priority": priority,
                                    "request_ids": sorted(ids), "reason": "Staff review of same-priority competition"})
    tied_ids = {rid for tie in tie_reviews for rid in tie["request_ids"]}
    pending_tie_proposals = [o for o in chosen if o["request_id"] in tied_ids]
    chosen = [o for o in chosen if o["request_id"] not in tied_ids]
    for rid in tied_ids:
        review[rid] = (
            "Same-priority competition with missing or identical submission times: staff must decide."
            if first_come_verified else
            "Submission-order tie-break was not verified within the solver time limit; staff must decide."
        )
    graduating_e4_competitions=[]
    for key,resource in resources.items():
        ids={c.request for c in candidates if key in c.resources and request_map[c.request].get('class_level')=='E4'
             and request_map[c.request].get('graduating_this_term') is True}
        if len(ids)>resource.remaining and len(ids)>1:
            graduating_e4_competitions.append({'resource':key,'request_ids':sorted(ids),
                'reason':'Try a staff-approved capacity increase or a new section for graduating E4 students.'})
    expansion_scenario = None
    if historical_course_limits is not None:
        limits = {str(k): int(v) for k, v in historical_course_limits.items() if int(v) > 0}
        scenario_resources = {}
        for key, resource in resources.items():
            course = (section_course_groups or {}).get(key,resource.balance_group)
            if (str(key).startswith('section:') and course in limits and
                    resource.capacity is not None and resource.occupied <= resource.capacity):
                scenario_resources[key] = replace(resource, extra_limit=limits[course], expansion_group=course)
            else:
                scenario_resources[key] = resource
        sc,sr,sl,scenario_advisory=prepare_advisory(candidates,source_options,scenario_resources,proposal_conflicts,limits,fixed_proposals=fixed_proposals)
        planned, scenario_first_come_verified = _allocate_first_come(sc, sr, timestamps, expansion_limits=sl, balance_first=balance_first)
        planned=public_result(planned)
        expansion_scenario = {
            'staff_approval_required': True,
            'basis': 'Retrospective course-level historical over-capacity used as a scenario limit, not an authorization.',
            'proposals': [source_options[i] for i in planned.chosen],
            'additional_seats_by_section': planned.additions,
            'submission_priority_verified': scenario_first_come_verified,
            'optimizer_diagnostics': planned.diagnostics,
            'advisory_clash_priority': scenario_advisory,
        }
    return {"proposals": chosen, "allocation_policy": allocation_policy,
            "pending_tie_proposals": pending_tie_proposals,
            "staff_review": review, "priority_ties": tie_reviews,
            "primary_optimizer_diagnostics": primary_result.diagnostics,
            "fallback_optimizer_diagnostics": fallback_diagnostics,
            "fallback_used": using_fallback,
            "advisory_clash_priority": main_advisory,
            "tree_category_departures": [{"request_id":o['request_id'],"crn":o['crn'],
                 "reason":"Explicit user choice" if o['request_id'] in manual_choices else
                          "Feasible section selected after maximizing course access and balancing occupancy" if balance_first else
                          "Requested section is the only listed section" if o['request_id'] in only_listed_requested_option else
                          "Requested section is the only feasible section" if o['request_id'] in only_requested_option else
                          "Requested lab preferred at equal or lower occupancy" if o['request_id'] in lab_requested_ties and not using_fallback
                          else "Alternative chosen in a joint solution with more placements"}
                for o in chosen if o.get('tree_category_departure')],
            "requested_section_in_timetable": requested_section_in_timetable,
            "graduating_e4_competitions": graduating_e4_competitions,
            "rerun_after_tie_decision": bool(tie_reviews),
            "submission_priority_verified": first_come_verified,
            "historical_expansion_scenario": expansion_scenario,
            "optimizer_diagnostics": result.diagnostics}


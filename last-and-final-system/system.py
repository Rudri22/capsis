"""Feasibility -> approved tree -> PR #53 joint proposals.

Requires an explicitly prepared, term-scoped evidence snapshot. It does not
register students, open sections, or infer missing request-time evidence.
"""
from feasibility_stage import check_options
from joint_stage import propose
from predict_stage import predict
from candidate_evidence import SeatEvidence, assess_seat
from dataclasses import replace
from proposal_timetables import prepare as prepare_proposal_timetables, report as proposal_timetable_report
from tree_extension import extend_tree


def run_system(*, term_code, checker, features, requests, options, resources, resource_term_code, model_artifact=None, historical_course_limits=None, approved_section_expansions=None, manual_choices=None, section_course_groups=None,allocation_policy='tree_extension'):
    requests = [dict(r) for r in requests]
    options = [dict(o) for o in options]
    ids = {r["request_id"] for r in requests}
    if len(ids) != len(requests) or set(features.index) != ids:
        raise ValueError("Requests and tree feature rows must match one to one")
    if checker.config is None or checker.config.mode("R5") != "warn":
        raise ValueError("Time clashes must be reported as warnings under the approved policy")
    if checker.config.mode("R3") != "off":
        raise ValueError("Prerequisite checking is disabled for this experiment")
    if str(term_code) == "202710" and not getattr(checker, "confirmed_fall_timetable", False):
        raise ValueError("Fall allocations require the user-confirmed request-time timetable")
    if str(term_code) != "202710" and getattr(checker, "historical_schedules", None) is None:
        raise ValueError("Training terms require an explicitly sourced historical timetable reconstruction")
    checks = check_options(checker, term_code, [(o["request_id"], o["crn"]) for o in options])
    request_map = {r['request_id']: r for r in requests}
    checked_options = []
    for option, checked in zip(options, checks):
        r5 = next(r for r in checked["rules"] if r["rule"] == "R5")
        clash = True if r5["violated"] else False if r5["status"] == "PASS" else None
        option.update({"hard_failure": checked["hard_failure"], "clash": clash,
                       "clash_evidence": 'as_checked',
                       "feasibility_rules": checked["rules"]})
        checked_options.append(option)
    tree_decisions = predict(features, artifact_path=model_artifact) if model_artifact is not None else predict(features)
    for request in requests:
        request["prediction"] = tree_decisions.loc[request["request_id"]]
    proposal_conflicts=prepare_proposal_timetables(checker,requests,checked_options)
    kwargs=dict(resource_term_code=resource_term_code,historical_course_limits=historical_course_limits,
        approved_section_expansions=approved_section_expansions,manual_choices=manual_choices,
        proposal_conflicts=proposal_conflicts,section_course_groups=section_course_groups)
    if allocation_policy=='tree_extension':
        result=extend_tree(term_code,requests,checked_options,resources,allocator=propose,**kwargs)
    elif allocation_policy=='legacy_joint':
        result=propose(term_code,requests,checked_options,resources,**kwargs)
    else:
        raise ValueError('Unknown allocation policy')
    result["tree_predictions"] = tree_decisions.to_dict()
    result['student_actions'] = []
    for option in result['proposals']:
        r5 = next(rule for rule in option['feasibility_rules'] if rule['rule'] == 'R5')
        if r5['violated']:
            result['student_actions'].append({
                'request_id': option['request_id'], 'crn': option['crn'],
                'action': 'Ask the student to resolve the conflicting registration; staff can help if needed.',
                'evidence': r5.get('detail', ''),
            })
    result['combined_timetable']=proposal_timetable_report(result['proposals'],proposal_conflicts)
    result['combined_timetable']['requests_with_unknown_student']=[r['request_id'] for r in requests if not r.get('student')]
    for key,message in [('requests_with_overlaps','Combined proposed timetable contains an advisory overlap; staff and student must review the conflicting suggestions.'),
                        ('requests_with_unknown_pairs','Combined proposed timetable has unknown meeting comparisons; staff must verify timing.')]:
        for rid in result['combined_timetable'][key]:
            previous=result['staff_review'].get(rid,'')
            result['staff_review'][rid]=(previous+' '+message).strip()
            result['student_actions'].append(dict(request_id=rid,action=message,evidence='Combined proposed timetable'))
    conflicting=set(result['combined_timetable']['requests_with_overlaps'])
    unknown=set(result['combined_timetable']['requests_with_unknown_pairs'])
    unknown.update(result['combined_timetable']['requests_with_unknown_student'])
    for option in result['proposals']:
        rid=option['request_id']
        option['combined_proposal_clash']=True if rid in conflicting else None if rid in unknown else False
        option['effective_clash']=True if option['clash'] is True or rid in conflicting else None if option['clash'] is None or rid in unknown else False
    scenario=result.get('historical_expansion_scenario')
    if scenario is not None:
        scenario['combined_timetable']=proposal_timetable_report(scenario['proposals'],proposal_conflicts)
    result['pending_tie_combined_timetable']=proposal_timetable_report([*result['proposals'],*result['pending_tie_proposals']],proposal_conflicts)
    from collections import Counter
    new_demand = Counter(r.get('course_group',r.get('course')) for r in requests if r['prediction'] == 'new section' and not r.get('any_section'))
    result["new_section_recommendations"] = [
        {"request_id": r["request_id"], "course": r.get('course_group',r.get("course")),
         "unmet_demand": new_demand[r.get('course_group',r.get("course"))],
         "staff_confirmation_required": True}
        for r in requests if r["prediction"] == "new section" and not r.get('any_section')
    ]
    selected_ids = {o["request_id"] for o in result["proposals"]} | set(result['requested_section_in_timetable'])
    request_map = {r["request_id"]: r for r in requests}
    increases = []
    for option in checked_options:
        rid = option["request_id"]
        request = request_map[rid]
        evidence = option.get("seat_evidence")
        if rid in selected_ids or option["hard_failure"] or not isinstance(evidence, SeatEvidence):
            continue
        requested_set={str(x) for x in request.get('requested_crns',[]) if x}
        if not requested_set and request.get('requested_crn'):
            requested_set={str(request['requested_crn'])}
        requested = bool(request.get('any_section')) or str(option['crn']) in requested_set
        if allocation_policy=='tree_extension':
            from tree_routes import allowed_by_route
            route=result['tree_extension']['routes'][rid]
            if not allowed_by_route(request,option,route):
                continue
        elif (request["prediction"] not in ("requested section", "another section") or
                (not request.get('any_section') and requested != (request["prediction"] == "requested section"))):
            continue
        extra = (approved_section_expansions or {}).get(option.get('section_resource'))
        if extra is not None and evidence.capacity is not None:
            evidence = replace(evidence, authorized_maximum=evidence.capacity + extra)
        assessment = assess_seat(evidence)
        if assessment["status"] == "capacity_increase_needs_review":
            increases.append({"request_id": rid, "course": request.get("course"), "crn": option["crn"],
                              "reason": assessment["reason"], "staff_approval_required": True})
    result["capacity_increase_requests"] = increases
    return result


"""Validate fixed tree recommendations, then allocate only alternatives/jokers.

The reservation check cannot select a different CRN. It uses the shared PR53
resource engine to resolve competition between fixed recommendations, preserving
department priorities and review of unresolved ties. No requested-section row
enters the section-choosing allocator.
"""
from collections import Counter
from dataclasses import replace

from joint_stage import Candidate, Resource, _allocate_first_come, _submission_time, propose
from priority_context import priority_context, priority_score
from advisory_clashes import prepare as prepare_advisory, public_result, adjacency, effective_priority
from tree_routes import route_requests, requested_crns, allowed_by_route


def _authorized(resources,approved):
    resources=dict(resources)
    if not all(isinstance(v,Resource) for v in resources.values()) or any(r.extra_limit for r in resources.values()):
        raise ValueError('Reservations need the original PR53 resource facts and explicit section allowances')
    for key,total in (approved or {}).items():
        if key not in resources or not str(key).startswith('section:'):
            raise ValueError('Approved expansion must identify an existing section')
        r=resources[key]
        if type(total) is not int or total<0 or r.capacity is None:
            raise ValueError('Invalid approved section allowance')
        resources[key]=replace(r,extra_limit=max(0,total-max(0,int(r.occupied-r.capacity))))
    return resources


def reserve_requested(requests,options,resources,*,approved,manual_choices,proposal_conflicts,total_requests):
    """Accept/review fixed CRNs only; never search for an alternative section."""
    expanded=_authorized(resources,approved)
    by_id={r['request_id']:r for r in requests}
    review={};held={};candidates=[];sources=[]
    manual_choices={k:v for k,v in manual_choices.items() if k in by_id}
    timestamps={rid:_submission_time(r.get('submitted_at')) for rid,r in by_id.items()}
    for row in requests:
        rid=row['request_id'];choice=manual_choices.get(rid)
        wanted={str(choice)} if choice is not None else requested_crns(row)
        if row.get('already_registered_crn') and choice is None:
            held[rid]=str(row['already_registered_crn'])
            review[rid]='Requested section appears in supplied timetable; verify timing and whether the request still needs placement.'
            continue
        if len(wanted)!=1:
            review[rid]='No single requested CRN is fixed; staff must confirm the section.'
            continue
        matches=[o for o in options if o['request_id']==rid and str(o['crn']) in wanted]
        if len(matches)>1:
            raise ValueError('Duplicate fixed requested-section candidate')
        if not matches:
            review[rid]='Fixed requested CRN is not among the supplied section options; staff must verify it.'
            continue
        option=dict(matches[0]);keys=[option.get('section_resource'),*option.get('room_resources',[])]
        if option['hard_failure'] or option.get('resource_evidence_missing'):
            review[rid]='Fixed requested section needs review of feasibility or resource evidence.'
            continue
        if not option.get('section_resource') or not option.get('room_resources') or len(keys)!=len(set(keys)) or any(k not in resources for k in keys):
            raise ValueError('Fixed recommendation needs complete section and room resources')
        context=priority_context(semester_type=row['semester_type'],class_level=row['class_level'],
                                 technical_elective=row['technical_elective'],clash=option['clash'])
        priority=priority_score(context,total_requests)
        if priority is None:
            if rid not in manual_choices:
                review[rid]='Semester, class level, or clash status needs review.'
                continue
            priority=0
        if rid in manual_choices:
            priority+=(total_requests+1)**4
        candidates.append(Candidate(request=rid,resources={k:1 for k in keys},priority=priority))
        effective_route='joker' if row.get('any_section') else row['prediction']
        option.update(proposal_origin='staff override' if choice is not None else 'tree requested section',
                      tree_category_departure=choice is not None and not allowed_by_route(row,option,effective_route))
        sources.append(option)
    prepared,checked,limits,advisory=prepare_advisory(candidates,sources,expanded,proposal_conflicts)
    selected,ordered=_allocate_first_come(prepared,checked,timestamps,expansion_limits=limits)
    selected=public_result(selected)
    graph=adjacency(sources,proposal_conflicts)
    ties=[]
    for key,resource in expanded.items():
        priorities={}
        for i,c in enumerate(candidates):
            if key in c.resources:
                rank=effective_priority(i,candidates,sources,graph,selected.chosen)
                priorities.setdefault(rank,set()).add(c.request)
        chosen_ids={candidates[i].request for i in selected.chosen}
        for rank,ids in priorities.items():
            times=[timestamps[r] for r in ids]
            unresolved=not ordered or any(t is None for t in times) or len(set(times))<len(times)
            available=resource.remaining+resource.extra_limit*resource.extra_unit
            if unresolved and len(ids)>available and ids&chosen_ids and ids-chosen_ids:
                ties.append(dict(resource=key,priority=rank,request_ids=sorted(ids),reason='Staff review of fixed requested-section competition'))
    tied={rid for tie in ties for rid in tie['request_ids']}
    chosen=[sources[i] for i in selected.chosen if candidates[i].request not in tied]
    pending=[sources[i] for i in selected.chosen if candidates[i].request in tied]
    actual={o['request_id'] for o in chosen}
    for row in requests:
        rid=row['request_id']
        if rid in tied:
            review[rid]='Same-priority competition with missing or identical submission times: staff must decide.'
        elif rid not in actual and rid not in review:
            review[rid]='No fixed requested-section reservation under the supplied constraints; staff must review.'
    if any(v is not None and rid not in actual for rid,v in manual_choices.items()):
        raise ValueError('An explicit staff section choice could not be reserved under the supplied constraints')
    reservations=Counter(k for option in chosen for k in [option['section_resource'],*option['room_resources']])
    # Hold every potentially affected resource conservatively until staff break
    # a tie; the allocator cannot spend seats reserved for an unresolved choice.
    for key,resource in expanded.items():
        possible={c.request for c in candidates if c.request in tied and key in c.resources}
        available=max(0,resource.remaining+resource.extra_limit*resource.extra_unit-reservations[key])
        reservations[key]+=min(len(possible),int(available))
    remaining={}
    used_extra={}
    for key,resource in resources.items():
        consumed=reservations[key]
        allowed=expanded[key]
        if consumed>allowed.remaining+allowed.extra_limit*allowed.extra_unit+1e-9:
            raise ValueError('Fixed requested reservations exceeded an authorized resource')
        remaining[key]=replace(resource,remaining=max(0,resource.remaining-consumed),
                               occupied=resource.occupied+consumed)
        if str(key).startswith('section:'):
            used_extra[key]=max(0,consumed-resource.remaining)
    return dict(proposals=chosen,pending=pending,potential_pending=[o for o in sources if o['request_id'] in tied],
        staff_review=review,requested_section_in_timetable=held,priority_ties=ties,resources=remaining,
        reservations=dict(reservations),additional_seats_used=used_extra,optimizer=selected.diagnostics,
        confirmed_additional_seats_used={key:max(0,sum(key in [o['section_resource'],*o['room_resources']] for o in chosen)-resource.remaining)
            for key,resource in resources.items() if str(key).startswith('section:')},
        advisory_clash_priority=advisory)


def _mark_fixed_timing(options,fixed,pending,pairs):
    fixed_keys={(o['request_id'],str(o['crn'])) for o in fixed}
    pending_keys={(o['request_id'],str(o['crn'])) for o in pending}
    for option in options:
        key=(option['request_id'],str(option['crn']))
        states=[]
        for pair in pairs:
            a,b=tuple(pair['a']),tuple(pair['b'])
            other=b if a==key else a if b==key else None
            if other in fixed_keys:states.append(pair['status'])
            elif other in pending_keys and pair['status']!='clear':states.append('unknown')
        option['clash_before_requested_reservations']=option['clash']
        if 'overlap' in states:
            option['clash']=True;option['clash_evidence']='Includes fixed requested-section recommendation'
        elif 'unknown' in states and option['clash'] is not True:
            option['clash']=None;option['clash_evidence']='Unknown comparison with fixed/pending requested recommendation'


def _combined_diagnostics(reserved,allocated,placements):
    optimal=reserved['optimal'] and allocated['optimal']
    return dict(status='Optimal' if optimal else 'Stage incomplete',optimal=optimal,placements=placements,
        placement_upper_bound=(reserved.get('placement_upper_bound') or reserved['placements'])+(allocated.get('placement_upper_bound') or allocated['placements']) if optimal else None,
        completed_objectives=['requested reservations','allocator placements','allocator priority','allocator score','allocator balance'] if optimal else [],
        stopped_at=None if optimal else 'See stage diagnostics',
        elapsed_seconds=reserved.get('elapsed_seconds',0)+allocated.get('elapsed_seconds',0),
        objective_values={'placements':placements},
        scope='Requested reservations first. Optimality is per stage, not an unconstrained all-request allocation.',
        phases={'requested_reservations':reserved,'allocator':allocated})


def extend_tree(term_code,requests,options,resources,*,resource_term_code,historical_course_limits=None,
                approved_section_expansions=None,manual_choices=None,proposal_conflicts=(),section_course_groups=None,
                allocator=propose):
    if str(term_code)!=str(resource_term_code):
        raise ValueError('Resource inventory must explicitly match the request semester')
    routes=route_requests(requests)
    mapping={r['request_id']:r for r in requests}
    if any(str(row.get('term_code'))!=str(term_code) for row in [*requests,*options]):
        raise ValueError('All requests and options must belong to the declared semester')
    if any(o['request_id'] not in mapping for o in options):
        raise ValueError('Option has no matching request')
    manual=dict(manual_choices or {})
    if set(manual)-set(mapping):raise ValueError('Manual choice references an unknown request')
    explicit={rid for rid,value in manual.items() if value is not None}
    fixed_ids={rid for rid,route in routes.items() if route=='requested section'}|explicit
    fixed_requests=[r for r in requests if r['request_id'] in fixed_ids]
    reserved=reserve_requested(fixed_requests,options,resources,approved=approved_section_expansions,
        manual_choices=manual,proposal_conflicts=proposal_conflicts,total_requests=len(requests))
    eligible_ids={rid for rid,route in routes.items() if route in {'another section','joker'}}-explicit
    eligible=[]
    for r in requests:
        if r['request_id'] in eligible_ids:
            row=dict(r,tree_prediction=r['prediction'],prediction='another section',allocation_route=routes[r['request_id']])
            eligible.append(row)
    candidate_options=[dict(o,proposal_origin='allocator '+routes[o['request_id']]) for o in options
        if o['request_id'] in eligible_ids and allowed_by_route(mapping[o['request_id']],o,routes[o['request_id']])]
    _mark_fixed_timing(candidate_options,reserved['proposals'],reserved['potential_pending'],proposal_conflicts)
    adjusted_limits=dict(historical_course_limits or {}) if historical_course_limits is not None else None
    if adjusted_limits is not None:
        for key,used in reserved['additional_seats_used'].items():
            group=(section_course_groups or {}).get(key,resources[key].balance_group)
            if group in adjusted_limits:adjusted_limits[group]=max(0,adjusted_limits[group]-int(used))
    result=allocator(term_code,eligible,candidate_options,reserved['resources'],resource_term_code=resource_term_code,
        historical_course_limits=adjusted_limits,approved_section_expansions=approved_section_expansions,
        manual_choices={rid:value for rid,value in manual.items() if rid in eligible_ids},
        proposal_conflicts=proposal_conflicts,section_course_groups=section_course_groups,fixed_proposals=reserved['proposals'])
    allocator_diagnostics=result['optimizer_diagnostics']
    result['proposals']=reserved['proposals']+result['proposals']
    result['pending_tie_proposals']=reserved['pending']+result['pending_tie_proposals']
    result['staff_review']={**reserved['staff_review'],**result['staff_review']}
    result['requested_section_in_timetable']={**reserved['requested_section_in_timetable'],**result['requested_section_in_timetable']}
    for row in requests:
        rid=row['request_id'];route=routes[rid]
        if rid in fixed_ids or rid in eligible_ids:continue
        if row.get('already_registered_crn'):
            result['requested_section_in_timetable'][rid]=str(row['already_registered_crn'])
            reason='Requested section appears in supplied timetable; verify timing and whether the request still needs placement.'
        else:
            reason='Rejection prediction requires staff review.' if route=='rejected' else 'New section recommended; staff must confirm details.'
        result['staff_review'][rid]=reason
    result['priority_ties']=reserved['priority_ties']+result['priority_ties']
    result['rerun_after_tie_decision']=bool(result['priority_ties'])
    result['optimizer_diagnostics']=_combined_diagnostics(reserved['optimizer'],allocator_diagnostics,len(result['proposals']))
    scenario=result.get('historical_expansion_scenario')
    if scenario is not None:
        scenario['proposals']=reserved['proposals']+scenario['proposals']
        additions=Counter(scenario['additional_seats_by_section'])
        additions.update({k:v for k,v in reserved['confirmed_additional_seats_used'].items() if v})
        scenario['additional_seats_by_section']=dict(additions)
        scenario['optimizer_diagnostics']=_combined_diagnostics(reserved['optimizer'],scenario['optimizer_diagnostics'],len(scenario['proposals']))
        scenario['basis']+=' Fixed requested recommendations and their reservations stay unchanged in this scenario.'
    result['tree_category_departures']=[{'request_id':o['request_id'],'crn':o['crn'],'reason':'Explicit staff section choice'}
        for o in reserved['proposals'] if o.get('tree_category_departure')]+result['tree_category_departures']
    result['tree_extension']={
        'routes':routes,'route_counts':dict(Counter(routes.values())),
        'allocator_input_request_ids':[r['request_id'] for r in eligible],
        'allocator_input_options':len(candidate_options),
        'requested_stage_request_ids':[r['request_id'] for r in fixed_requests],
        'requested_section_suggestions':sum(o['proposal_origin']=='tree requested section' for o in reserved['proposals']),
        'staff_override_suggestions':sum(o['proposal_origin']=='staff override' for o in reserved['proposals']),
        'staff_override_request_ids':sorted(explicit),
        'fixed_stage_suggestions':len(reserved['proposals']),
        'requested_resource_reservations':reserved['reservations'],
        'requested_confirmed_additional_seats':reserved['confirmed_additional_seats_used'],
        'allocator_suggestions':len(result['proposals'])-len(reserved['proposals']),
        'joker_overrides_tree_category':True,'requested_reservations_first':True,
        'requested_reservation_optimizer':reserved['optimizer'],'allocator_optimizer':allocator_diagnostics}
    return result

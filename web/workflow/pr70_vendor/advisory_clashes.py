"""Encode advisory joint timetable clashes with the unmodified PR #53 engine.

Internal expandable resources encode one binary clash flag per selected option,
not a hard incompatibility. Academic priority precedes the number of affected
requests; the optimal clash count is locked before submission order and balance.
"""
from dataclasses import replace

from capsis_allocation import Resource, allocate

PREFIX='__advisory_clash__:'
GROUP=PREFIX+'budget'


def adjacency(options,pairs):
    indices={(o['request_id'],str(o['crn'])):i for i,o in enumerate(options)}
    neighbors={i:set() for i in range(len(options))}
    for pair in pairs:
        if pair['status']!='overlap':continue
        a,b=indices.get(tuple(pair['a'])),indices.get(tuple(pair['b']))
        if a is not None and b is not None:
            neighbors[a].add(b);neighbors[b].add(a)
    return neighbors


def prepare(candidates,options,resources,pairs,expansion_limits=None,fixed_proposals=()):
    limits=dict(expansion_limits or {})
    graph=adjacency(options,pairs)
    fixed={(o['request_id'],str(o['crn'])):o for o in fixed_proposals}
    indices={(o['request_id'],str(o['crn'])):i for i,o in enumerate(options)}
    fixed_baseline={o['request_id'] for o in fixed_proposals if o['clash'] is True}
    fixed_links={rid:set() for rid,_ in fixed}
    for pair in pairs:
        if pair['status']!='overlap':continue
        a,b=tuple(pair['a']),tuple(pair['b'])
        if a in fixed and b in fixed:
            fixed_baseline.update([a[0],b[0]])
        if a in fixed and b in indices:fixed_links[a[0]].add(indices[b])
        if b in fixed and a in indices:fixed_links[b[0]].add(indices[a])
    if not any(graph.values()) and not any(fixed_links.values()):
        return candidates,resources,limits,dict(active=False)
    if any(str(key).startswith(PREFIX) for key in resources) or GROUP in limits:
        raise ValueError('Internal advisory resource name collision')
    resources=dict(resources)
    adjusted=[replace(c,resources=dict(c.resources),priority=c.priority-int(options[i]['clash'] is False))
              for i,c in enumerate(candidates)]
    count=len({c.request for c in candidates})+len(fixed_links)
    # Already-known R5 clashes count once even when a new-proposal clash also exists.
    known=[i for i,o in enumerate(options) if o['clash'] is True]
    if known:
        key=PREFIX+'existing'
        resources[key]=Resource(remaining=0,extra_limit=count,extra_cost=1,expansion_group=GROUP)
        for i in known:adjusted[i].resources[key]=1
    for i,neighbors in graph.items():
        if not neighbors or options[i]['clash'] is True:continue
        # At most one option per neighboring request can be selected. With the
        # owner selected, one binary extra unit is needed if ANY neighbor is picked.
        size=len({candidates[j].request for j in neighbors})
        key=PREFIX+str(i)
        resources[key]=Resource(remaining=size,extra_limit=1,extra_unit=size,
                                extra_cost=1,expansion_group=GROUP)
        adjusted[i].resources[key]=size
        for j in neighbors:adjusted[j].resources[key]=1
    for n,(rid,neighbors) in enumerate(fixed_links.items()):
        if not neighbors or rid in fixed_baseline:continue
        size=len({candidates[j].request for j in neighbors})
        key=PREFIX+'fixed:'+str(n)
        resources[key]=Resource(remaining=0,extra_limit=1,extra_unit=size,extra_cost=1,expansion_group=GROUP)
        for j in neighbors:adjusted[j].resources[key]=1
    limits[GROUP]=count
    # Isolate the clash objective from existing capacity costs for this pass.
    probe_resources={k:replace(v,extra_cost=1 if str(k).startswith(PREFIX) else 0)
                     for k,v in resources.items()}
    probe=allocate([replace(c,value=0) for c in adjusted],probe_resources,
                   expansion_limits=limits,stable_order=False)
    completed=set(probe.completed_objectives)
    proven=(probe.optimal or ({'placements','score'} <= completed and
            ('priority' in completed or not any(c.priority for c in adjusted))))
    if not proven:
        raise ValueError('Joint advisory clash priority could not be verified; staff review required')
    selected=set(probe.chosen)
    affected={i for i in selected if options[i]['clash'] is True or graph[i]&selected}
    newly_affected_fixed={rid for rid,neighbors in fixed_links.items() if rid not in fixed_baseline and neighbors&selected}
    minimum=len(affected)+len(newly_affected_fixed)
    if sum(v for k,v in probe.additions.items() if str(k).startswith(PREFIX))!=minimum:
        raise ValueError('Joint clash resource accounting failed')
    limits[GROUP]=minimum
    resources={k:replace(v,extra_cost=0) if str(k).startswith(PREFIX) else v
               for k,v in resources.items()}
    return adjusted,resources,limits,dict(active=True,minimum_clashing_requests=minimum+len(fixed_baseline),
        fixed_baseline_clashing_requests=len(fixed_baseline),
        objective_order='placements, academic priority, affected requests, submission order, tree preference and balance',
        probe=probe.diagnostics)


def effective_priority(index,candidates,options,graph,selected):
    base=candidates[index].priority
    if options[index]['clash'] is True:return base
    return base-int(bool(graph[index]&set(selected)))


def public_result(result):
    return replace(result,additions={k:v for k,v in result.additions.items() if not str(k).startswith(PREFIX)})

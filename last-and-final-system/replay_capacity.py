"""Cohort-conserving capacity inputs for the retrospective allocation replay.

This is conditional on selected department placements being included in the
archived counts. It is not a verified live request-time inventory. No archive
or approved original estimate is overwritten.
"""
from collections import defaultdict
import re
import pandas as pd

CAPACITY_BASIS = 'archived_counts_minus_selected_cohort_v1'


def integer(value):
    try:
        n=float(value)
        return int(n) if pd.notna(n) and n.is_integer() else None
    except (ValueError,TypeError):return None


def cohort_snapshot(sections,requests,decisions,request_ids,term):
    if not sections.index.is_unique or not requests.index.is_unique or not decisions.index.is_unique:
        raise ValueError('Capacity reconciliation requires unique source keys')
    ids=list(request_ids)
    if len(set(ids))!=len(ids) or not set(ids)<=set(requests.index)&set(decisions.index):
        raise ValueError('Capacity cohort is duplicated or missing source records')
    seats=[]
    for rid in ids:
        r,d=requests.loc[rid],decisions.loc[rid]
        if str(r.term_code)!=str(term):raise ValueError('Capacity cohort has another term')
        if not str(d.outcome).startswith('placed'):continue
        crn=str(d.placed_crn).removesuffix('.0')
        if crn not in sections.index:raise ValueError('Recorded cohort placement is absent from capacity inventory')
        s=sections.loc[crn]
        codes={str(r.course),str(r.get('cross_listed_as',''))}
        if str(s.course) not in codes:raise ValueError('Recorded placement course differs from request')
        if not str(r.student).strip():raise ValueError('Capacity reconciliation needs known student groups')
        seats.append((str(r.student),crn))
    # One student/CRN is one physical seat, even if referenced by two records.
    unique_seats=set(seats)
    counts={crn:sum(c==crn for _,c in unique_seats) for crn in set(c for _,c in unique_seats)}
    rows=[]
    for crn,s in sections.iterrows():
        archived=integer(s.enrolled)
        previous=integer(s.estimated_start_enrollment_all_used_overrides)
        selected=counts.get(str(crn),0)
        background=None;problems=[]
        if archived is None or archived<0:problems.append('archived enrollment unknown or negative')
        else:
            background=archived-selected
            if background<0:problems.append('selected cohort seats exceed archived enrollment')
        # Retain the original contradiction flag; a different reconstruction
        # does not establish that the source disagreement has been resolved.
        if previous is not None and previous<0:problems.append('negative original estimate requires review')
        conserved=archived is not None and background is not None and background+selected==archived
        if not conserved and not problems:raise ValueError('Capacity conservation check failed')
        rows.append(dict(crn=str(crn),course=s.course,archived_enrollment=archived,
            selected_recorded_seats=selected,protected_background=background,
            original_start_estimate=previous,
            background_minus_original=background-previous if background is not None and previous is not None else None,
            conservation_passed=conserved,capacity_basis=CAPACITY_BASIS,
            status='usable_conditional_reconstruction' if not problems else '; '.join(problems)))
    result=pd.DataFrame(rows).set_index('crn',drop=False)
    return result,dict(selected_requests=len(ids),selected_placement_records=len(seats),
        distinct_selected_seats=len(unique_seats),basis=CAPACITY_BASIS,
        assumption='Selected recorded placements are included in archived enrollment; archive timing is unverified.',
        usable_sections=int(result.status.eq('usable_conditional_reconstruction').sum()),
        sections_requiring_review=result.loc[~result.status.eq('usable_conditional_reconstruction'),'crn'].tolist())


def minute(value):
    m=re.fullmatch(r'(\d{1,2}):(\d{2})',str(value))
    if not m:return None
    h,mi=map(int,m.groups())
    return h*60+mi if h<24 and mi<60 else None


def room_inventory(meetings,snapshot,no_fixed):
    """Protect all observed overlapping room users, including noncohort courses."""
    slots=defaultdict(list);problems=defaultdict(set);seen=set();unscheduled=set();uncertain_rooms=set()
    confirmed={(str(r.term_code),r.course,str(r.crn)) for r in no_fixed.itertuples()
        if r.meeting_mode=='online_no_fixed_meeting' and r.evidence=='user_confirmed'}
    for row in meetings.itertuples():
        crn=str(row.crn);seen.add(crn)
        if (str(row.term_code),row.course,crn) in confirmed:
            unscheduled.add(crn);continue
        room=' '.join(str(row.room).upper().split());days=str(row.days)
        start,end=minute(row.start_24),minute(row.end_24)
        capacity=integer(row.room_capacity)
        if not room or room in ('TBA','TBD'):
            problems[crn].add('physical room unknown');continue
        if not re.fullmatch('[MTWRFSU]+',days) or start is None or end is None or end<=start:
            problems[crn].add('room meeting time unknown');uncertain_rooms.add(room);continue
        if capacity is None or capacity<=0:
            problems[crn].add('physical room capacity unknown');capacity=None
        for day in set(days):slots[(room,day)].append((start,end,crn,capacity))
    resources={};by_section=defaultdict(list)
    for (room,day),rows in sorted(slots.items()):
        edges=sorted({v for a,b,_,_ in rows for v in (a,b)})
        for start,end in zip(edges,edges[1:]):
            active=[r for r in rows if r[0]<end and r[1]>start]
            if not active:continue
            members=sorted({r[2] for r in active});caps={r[3] for r in active}
            issue=None
            if room in uncertain_rooms:issue='another meeting in this room has unknown timing'
            elif len(caps)!=1 or None in caps:issue='unknown or conflicting physical capacity for overlapping room use'
            elif any(c not in snapshot.index or snapshot.loc[c,'status']!='usable_conditional_reconstruction' for c in members):
                issue='a sharing section has unresolved background occupancy'
            if issue:
                for c in members:problems[c].add(issue)
                continue
            physical=next(iter(caps));occupied=sum(int(snapshot.loc[c,'protected_background']) for c in members)
            key=f'room:{room}:{day}:{start}-{end}'
            resources[key]=dict(room=room,day=day,start=start,end=end,members=members,
                physical_capacity=physical,protected_background=occupied,
                remaining=max(0,physical-occupied),preexisting_excess=max(0,occupied-physical))
            for c in members:by_section[c].append(key)
    for crn in snapshot.index:
        if crn not in seen:problems[crn].add('no meeting evidence')
        if crn in unscheduled:problems[crn].add('no fixed room meeting; staff must confirm allocation resources')
    return resources,by_section,{k:'; '.join(sorted(v)) for k,v in problems.items()}


def verify_proposals(proposals,snapshot,room_resources,resources_by_section):
    """Every new seat consumes its room resources; no switch release is presumed."""
    counts=defaultdict(int)
    for proposal in proposals:counts[str(proposal['crn'])]+=1
    room_checks=[]
    for key,r in room_resources.items():
        added=sum(counts[c] for c in r['members'])
        if added>r['remaining']:
            raise ValueError(f'Room accounting invariant failed for {key}')
        room_checks.append(dict(resource=key,protected_background=r['protected_background'],
            proposed_additions=added,projected_occupancy=r['protected_background']+added,
            physical_capacity=r['physical_capacity'],preexisting_excess=r['preexisting_excess']))
    for crn,n in counts.items():
        if snapshot.loc[crn,'status']!='usable_conditional_reconstruction' or not resources_by_section.get(crn):
            raise ValueError('Proposal lacks reconciled section/room background')
    return dict(checked=True,proposed_sections=sum(counts.values()),room_resources_checked=len(room_checks),
        additional_room_capacity_violations=0,rooms=room_checks)

"""Observed meeting evidence across the new proposals for each known student.

Unknown timing stays unknown. A clash is established only when every available
pair of meeting versions overlaps; no version is silently chosen as the truth.
"""
from collections import defaultdict
from itertools import combinations, product


def load_versions(clean_dir,resis_dir,term_code,no_fixed=()):
    """Retain every observed source version; do not resolve timing disagreements."""
    from capsis_model.schedules import load_section_meetings,timed_meetings
    frame=load_section_meetings(clean_dir,resis_dir)
    frame=frame[frame.term_code.eq(str(term_code))]
    versions={}
    for crn,group in frame.groupby('crn'):
        observed=[]
        for _,rows in group.groupby('meeting_source'):
            rows=rows.copy();rows['meeting_evidence_issue']=''
            observed.append(timed_meetings(rows))
        versions[str(crn)]=observed
    for term,course,crn in no_fixed:
        if str(term)==str(term_code):versions[str(crn)]=[[]]
    return versions


def _slots(meetings):
    slots=[]
    if not meetings:
        return None
    for meeting in meetings:
        if (not meeting.days or not set(meeting.days) <= set('MTWRFSU') or
                meeting.start is None or meeting.end is None or
                not 0 <= meeting.start < meeting.end <= 1440):
            return None
        slots.extend((day, int(meeting.start), int(meeting.end)) for day in sorted(set(meeting.days)))
    return list(dict.fromkeys(slots))


def _overlaps(a,b):
    return any(x[0]==y[0] and max(x[1],y[1]) < min(x[2],y[2]) for x in a for y in b)


def prepare(checker,requests,options):
    """Use known source identity and supplied meeting versions, never inferred IDs."""
    checked={}
    for row in requests:
        rid=row['request_id']
        if callable(getattr(checker,'request',None)):
            request,term=checker.request(rid);checked[rid]=(request,term)
            student=request.student.id
            if row.get('student') and str(row['student']) != str(student):
                raise ValueError('Request student differs from checked source identity')
            if student:
                row['student']=str(student)
            wanted={str(c) for c in row.get('requested_crns',[]) if c}
            if not wanted and row.get('requested_crn'):wanted={str(row['requested_crn'])}
            held=sorted({str(s.crn) for s in request.student.registrations if s.crn and
                (str(s.crn) in wanted or (row.get('any_section') and s.codes & request.codes))})
            if held:
                row['already_registered_crn']=held[0]
                row['already_registered_requested_crns']=held
    request_map={r['request_id']:r for r in requests}
    by_student=defaultdict(list)
    for option in options:
        rid=option['request_id'];row=request_map[rid]
        if not row.get('student'):
            continue
        versions=option.get('proposal_meeting_versions')
        if 'proposal_meeting_versions' not in option:
            versions=[None]
            if rid in checked and callable(getattr(checker,'option',None)):
                request,term=checked[rid];section=checker.option(request,term,option['crn']).section
                no_fixed=getattr(checker,'confirmed_no_fixed',set())
                if (str(row['term_code']),section.course,str(section.crn)) in no_fixed:
                    versions=[[]]
                else:
                    versions=[_slots(section.meetings)]
        if not versions:
            versions=[None]
        normalized=[]
        for version in versions:
            if version is None:
                normalized.append(None);continue
            rows=[]
            for day,start,end in version:
                if day not in 'MTWRFSU' or len(day)!=1 or not 0 <= start < end <= 1440:
                    raise ValueError('Invalid proposal meeting evidence')
                rows.append((day,float(start),float(end)))
            normalized.append(list(dict.fromkeys(rows)))
        option['proposal_meeting_versions']=normalized
        by_student[str(row['student'])].append(option)
    pairs=[]
    for student,group in by_student.items():
        for a,b in combinations(group,2):
            if a['request_id']==b['request_id'] or str(a['crn'])==str(b['crn']):
                continue
            states=[None if x is None or y is None else _overlaps(x,y)
                    for x,y in product(a['proposal_meeting_versions'],b['proposal_meeting_versions'])]
            status='overlap' if all(v is True for v in states) else 'clear' if all(v is False for v in states) else 'unknown'
            pairs.append(dict(student=student,a=[a['request_id'],str(a['crn'])],
                b=[b['request_id'],str(b['crn'])],status=status))
    return pairs


def report(proposals,pairs):
    selected={(o['request_id'],str(o['crn'])) for o in proposals}
    relevant=[p for p in pairs if tuple(p['a']) in selected and tuple(p['b']) in selected]
    clashes=[p for p in relevant if p['status']=='overlap']
    unknown=[p for p in relevant if p['status']=='unknown']
    return dict(checked_proposal_pairs=len(relevant),overlap_pairs=clashes,unknown_pairs=unknown,
        students_with_overlaps=len({p['student'] for p in clashes}),
        requests_with_overlaps=sorted({key[0] for p in clashes for key in (p['a'],p['b'])}),
        students_with_unknown_pairs=len({p['student'] for p in unknown}),
        requests_with_unknown_pairs=sorted({key[0] for p in unknown for key in (p['a'],p['b'])}))

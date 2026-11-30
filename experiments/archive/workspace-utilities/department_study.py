"""Paired retrospective comparison of frozen CAP-SIS outputs and department records."""
import argparse
from collections import Counter, defaultdict
import hashlib
import html
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

BASE=Path(__file__).resolve().parent.parent
ROOT=BASE/'work/capsis'
RUN=ROOT/'local-output/final-comparison'
READ=lambda path:pd.read_csv(path,dtype=str,keep_default_na=False)
NAMES={'department':'Department','original-34':'Original 34','original-11':'Original 11',
       'updated-34':'Updated 34','updated-11':'Updated 11'}


def number(value):
    try:
        value=float(value)
        return value if np.isfinite(value) else None
    except (ValueError,TypeError):return None


def preferences(requests,sections,corrections):
    result={}
    for rid,row in requests.iterrows():
        offered=set(sections[sections.course.isin({row.course,row.cross_listed_as})].index)
        text=row.requested_crn_raw.strip()
        if rid in corrections:
            choices={row.requested_crn}&offered;kind='user-corrected CRN'
        elif re.fullmatch(r'all\s+sec(?:tions?)?\.?',text,flags=re.I):
            choices=offered;kind='any section'
        else:
            choices=(set(re.findall(r'(?<!\d)\d{5}(?!\d)',text))|
                     ({row.requested_crn} if row.requested_crn else set()))&offered
            kind='explicit CRN(s)' if choices else 'unknown or invalid requested section'
        result[rid]={'choices':sorted(choices),'kind':kind}
    return result


def placement_counts(table,column,student='student'):
    # Cross-listed or duplicated references to the same student's seat count once.
    used=table[table[column].ne('')][[student,column]].drop_duplicates()
    return used[column].value_counts()


def paired_loads(enrolled,dept_counts,model_counts,releases=None):
    background=enrolled-dept_counts.reindex(enrolled.index,fill_value=0)
    if background.lt(0).any():
        raise ValueError('Recorded cohort placements exceed archived enrollment; no clipping allowed')
    projected=background+model_counts.reindex(enrolled.index,fill_value=0)
    if releases is not None:projected=projected-releases.reindex(enrolled.index,fill_value=0)
    return projected


def minute(value):
    m=re.fullmatch(r'(\d{1,2}):(\d{2})',str(value))
    if not m:return None
    h,mi=map(int,m.groups())
    return h*60+mi if h<24 and mi<60 else None


def room_intervals(meetings,affected):
    """Each physical room/day/time interval counts every active CRN once.

    Split at every observed meeting boundary, so partial overlaps and shared
    rooms are combined. Physical capacity disagreement makes an interval unknown.
    """
    slots=defaultdict(list);issues=defaultdict(set);seen=set()
    for row in meetings.itertuples():
        seen.add(row.crn)
        room=' '.join(row.room.upper().split());days=row.days
        start,end=minute(row.start_24),minute(row.end_24)
        cap=number(row.room_capacity)
        problems=[]
        if not room or room in ('TBA','TBD'):problems.append('room missing')
        if not re.fullmatch('[MTWRFSU]+',days):problems.append('days unknown')
        if start is None or end is None or end<=start:problems.append('meeting time unknown')
        if cap is None or cap<=0:problems.append('physical capacity unknown')
        if problems:
            issues[row.crn].update(problems)
            continue
        for day in set(days):slots[(room,day)].append((start,end,row.crn,cap))
    rows=[]
    for (room,day),items in slots.items():
        edges=sorted({t for a,b,_,_ in items for t in (a,b)})
        for start,end in zip(edges,edges[1:]):
            active=[x for x in items if x[0]<end and x[1]>start]
            crns=sorted({x[2] for x in active})
            if not set(crns)&affected:continue
            capacities={x[3] for x in active}
            if len(capacities)!=1:
                for crn in crns:issues[crn].add('conflicting physical capacities at overlapping meeting')
                continue
            rows.append({'room':room,'day':day,'start':start,'end':end,
                'duration':end-start,'capacity':next(iter(capacities)),'crns':crns})
    for crn in affected-seen:issues[crn].add('no archived meeting record')
    return rows,issues


def analyze(output):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    files={f'{version}-{n}':RUN/folder/f'fall_{n}_system_results.csv'
        for version,folder in [('original','original/last_final'),('updated','updated/results')]
        for n in ('34','11')}
    tables={key:READ(path).set_index('request_id') for key,path in files.items()}
    first=tables['updated-34']
    assert len(first)==188 and first.index.is_unique and first.student.nunique()==145
    for table in tables.values():
        assert table.index.equals(first.index)
        assert table[['student','course','recorded_placed_crn','recorded_tree_label','recorded_outcome']].equals(
            first[['student','course','recorded_placed_crn','recorded_tree_label','recorded_outcome']])
    section=READ(ROOT/'last_final_data/allocator data.csv')
    section=section[section.term_code.eq('202710')].set_index('crn')
    assert section.index.is_unique
    requests=READ(RUN/'original/sources/clean/requests.csv').set_index('request_id').loc[first.index]
    decisions=READ(RUN/'original/sources/clean/decisions.csv').set_index('request_id').loc[first.index]
    corrections=set(READ(ROOT/'last_final_data/other data/request corrections.csv').request_id)
    preference=preferences(requests,section,corrections)
    known={rid for rid,p in preference.items() if p['choices']}
    dept=first.copy();dept['proposed_crn']=dept.recorded_placed_crn.where(dept.recorded_outcome.str.startswith('placed'),'')
    plans={'department':dept,**tables}
    courses=sorted(first.course.unique());scope=section[section.course.isin(courses)].copy()
    enrolled=pd.to_numeric(section.enrolled,errors='coerce')
    published=pd.to_numeric(section.published_capacity_used,errors='coerce')
    dept_counts=placement_counts(dept,'proposed_crn')
    assert not set(dept_counts.index)-set(section.index)
    for rid,row in dept[dept.proposed_crn.ne('')].iterrows():
        assert section.loc[row.proposed_crn,'course'] in {row.course,requests.loc[rid,'cross_listed_as']}, 'Recorded placement course requires investigation'
    primary={'department':enrolled.copy()};released={'department':enrolled.copy()}
    for name,table in tables.items():
        counts=placement_counts(table,'proposed_crn')
        assert not set(counts.index)-set(section.index)
        primary[name]=paired_loads(enrolled,dept_counts,counts)
        assert abs(primary[name].sum()-enrolled.sum()-(counts.sum()-dept_counts.sum()))<1e-9
        used=table[table.proposed_crn.ne('') & table.switch_from_crn.ne('')]
        release=placement_counts(used,'switch_from_crn')
        released[name]=paired_loads(enrolled,dept_counts,counts,release)
    # Scope is identical across plans; unknown/negative values stay excluded.
    primary_valid=pd.concat(primary,axis=1).notna().all(axis=1)&pd.concat(primary,axis=1).ge(0).all(axis=1)
    release_valid=pd.concat(released,axis=1).notna().all(axis=1)&pd.concat(released,axis=1).ge(0).all(axis=1)
    def course_spreads(loads,ratios,valid):
        result={}
        for course,rows in scope.groupby('course'):
            if len(rows)<2:continue
            if not valid.reindex(rows.index,fill_value=False).all():continue
            result[course]={key:float((values.reindex(rows.index)/ratios.reindex(rows.index)).max()-
                (values.reindex(rows.index)/ratios.reindex(rows.index)).min()) for key,values in loads.items()}
        return result
    pub_valid=primary_valid&published.gt(0)&published.notna()
    pub_spreads=course_spreads(primary,published,pub_valid)
    release_pub_spreads=course_spreads(released,published,pub_valid&release_valid)
    meetings=READ(RUN/'original/sources/resis/meetings.csv')
    meetings=meetings[meetings.term_code.eq('202710')]
    no_fixed=READ(ROOT/'last-and-final-system/fall_no_fixed_meetings.csv')
    confirmed={(r.term_code,r.course,r.crn) for r in no_fixed.itertuples()
        if r.meeting_mode=='online_no_fixed_meeting' and r.evidence=='user_confirmed'}
    meetings=meetings[[tuple((r.term_code,r.course,r.crn)) not in confirmed for r in meetings.itertuples()]]
    intervals,issues=room_intervals(meetings,set(scope.index))
    resources=[];section_resources=defaultdict(list)
    for index,row in enumerate(intervals):
        members=row['crns']
        if not primary_valid.reindex(members,fill_value=False).all():
            for crn in set(members)&set(scope.index):issues[crn].add('a room-sharing member has unknown or invalid load')
            continue
        item=dict(row)
        item['loads']={key:float(values.reindex(members).sum()) for key,values in primary.items()}
        item['release_loads']={key:float(values.reindex(members).sum()) for key,values in released.items()} if release_valid.reindex(members,fill_value=False).all() else None
        resource_id=len(resources);resources.append(item)
        for crn in set(members)&set(scope.index):section_resources[crn].append(resource_id)
    physical_values={key:{} for key in plans}
    release_physical_values={key:{} for key in plans}
    for crn in scope.index:
        ids=section_resources[crn]
        if not ids or crn in issues:continue
        for key in plans:
            physical_values[key][crn]=max(resources[i]['loads'][key]/resources[i]['capacity'] for i in ids)
            if all(resources[i]['release_loads'] is not None for i in ids):
                release_physical_values[key][crn]=max(resources[i]['release_loads'][key]/resources[i]['capacity'] for i in ids)
    physical_spreads={};release_physical_spreads={}
    for course,rows in scope.groupby('course'):
        if len(rows)<2:continue
        if all(set(rows.index)<=set(physical_values[key]) for key in plans):
            physical_spreads[course]={key:max(values[c] for c in rows.index)-min(values[c] for c in rows.index) for key,values in physical_values.items()}
        if all(set(rows.index)<=set(release_physical_values[key]) for key in plans):
            release_physical_spreads[course]={key:max(values[c] for c in rows.index)-min(values[c] for c in rows.index) for key,values in release_physical_values.items()}
    excess_sections={c for resource in resources
        if any(v>resource['capacity'] for v in resource['loads'].values()) for c in resource['crns']}
    excess_courses=set(section.loc[list(excess_sections),'course'])
    clean_physical_spreads={course:values for course,values in physical_spreads.items() if course not in excess_courses}
    def mean_spread(values,key):
        return float(np.mean([v[key] for v in values.values()])) if values else None
    summary={}
    held=READ(RUN/'original/last_final/fall_user_request_time_enrollments.csv')
    held_pairs=set(zip(held.student,held.course))
    per_request=[]
    for name,table in plans.items():
        allocated=table.proposed_crn.ne('')
        preferred=pd.Series({rid:row.proposed_crn in preference[rid]['choices'] for rid,row in table.iterrows()})
        dep_preferred=pd.Series({rid:row.proposed_crn in preference[rid]['choices'] for rid,row in dept.iterrows()})
        placed_dept=dept.proposed_crn.ne('')
        course_held=pd.Series({rid:(row.student,row.course) in held_pairs for rid,row in table.iterrows()})
        gap=table.tree_prediction.ne(table.recorded_tree_label) if name!='department' else pd.Series(False,index=table.index)
        gains=preferred&~dep_preferred;losses=dep_preferred&~preferred
        valid_scope=scope.index.intersection(pub_valid.index[pub_valid])
        room_total=sum(r['capacity']*r['duration'] for r in resources)
        summary[name]={'course_placements_or_specific_proposals':int(allocated.sum()),
            'students_receiving_at_least_one':int(table[allocated].student.nunique()),
            'students_with_all_selected_requests_placed':int(allocated.groupby(table.student).all().sum()),
            'verifiable_requested_section_matches':int(preferred.sum()),'known_section_preferences':len(known),
            'requested_section_gains_vs_department':int(gains.sum()),'requested_section_losses_or_pending_vs_department':int(losses.sum()),
            'department_rejected_system_suggests':int((~placed_dept&allocated).sum()),
            'department_placed_system_pending':int((placed_dept&~allocated).sum()),
            'already_listed_course_without_new_proposal':int((~allocated&course_held).sum()),
            'course_present_or_proposed':int((allocated|course_held).sum()),
            'tree_category_mismatches':int(gap.sum()),
            'published_section_balance_gap':mean_spread(pub_spreads,name),
            'physical_room_bottleneck_balance_gap':mean_spread(physical_spreads,name),
            'physical_room_time_weighted_utilization':sum(r['loads'][name]*r['duration'] for r in resources)/room_total if room_total else None,
            'room_time_intervals_above_physical_capacity':sum(r['loads'][name]>r['capacity'] for r in resources),
            'max_physical_room_load_ratio':max((r['loads'][name]/r['capacity'] for r in resources),default=None),
            'published_limit_excess_in_known_sections':float((primary[name].reindex(valid_scope)-published.reindex(valid_scope)).clip(lower=0).sum()),
            'review_pending':None if name=='department' else int(table.staff_review.ne('').sum()),
            'net_release_sensitivity_published_gap':mean_spread(release_pub_spreads,name),
            'net_release_sensitivity_physical_gap':mean_spread(release_physical_spreads,name),
            'excluding_any_overcapacity_course_physical_gap':mean_spread(clean_physical_spreads,name)}
        if name=='department':continue
        for rid,row in table.iterrows():
            flags=[]
            if gains[rid]:flags.append('Potential requested-section gain')
            if losses[rid]:flags.append('Requested-section loss or pending')
            if not placed_dept[rid] and allocated[rid]:flags.append('Additional course proposal; staff validation needed')
            if placed_dept[rid] and not allocated[rid]:flags.append('Department placed; system pending')
            if row.proposed_crn and row.proposed_crn==row.recorded_placed_crn:flags.append('Same final section')
            if row.proposed_crn and row.recorded_placed_crn and row.proposed_crn!=row.recorded_placed_crn:flags.append('Different final section')
            per_request.append({'configuration':name,'request_id':rid,'student':row.student,'course':row.course,
                'department_category':row.recorded_tree_label,'tree_prediction':row.tree_prediction,
                'category_disagreement':bool(gap[rid]),'department_crn':dept.loc[rid,'proposed_crn'],
                'system_crn':row.proposed_crn,'known_preference':preference[rid],
                'department_matches_preference':bool(dep_preferred[rid]),'system_matches_preference':bool(preferred[rid]),
                'staff_review':row.staff_review,'flags':flags,
                'course_published_gap_department':pub_spreads.get(row.course,{}).get('department'),
                'course_published_gap_system':pub_spreads.get(row.course,{}).get(name),
                'course_physical_gap_department':physical_spreads.get(row.course,{}).get('department'),
                'course_physical_gap_system':physical_spreads.get(row.course,{}).get(name)})
    gap_table=[]
    main=tables['updated-34'];different=main[main.tree_prediction.ne(main.recorded_tree_label)]
    for (actual,predicted),rows in different.groupby(['recorded_tree_label','tree_prediction']):
        sub=[r for r in per_request if r['configuration']=='updated-34' and r['request_id'] in rows.index]
        gap_table.append({'department':actual,'tree':predicted,'requests':len(rows),
            'system_section_proposals':sum(bool(r['system_crn']) for r in sub),
            'potential_requested_section_gains':sum('Potential requested-section gain' in r['flags'] for r in sub),
            'requested_section_losses_or_pending':sum('Requested-section loss or pending' in r['flags'] for r in sub)})
    course_rows=[]
    for course in courses:
        rows=scope[scope.course.eq(course)]
        values={key:{'course_proposals':int((t.course.eq(course)&t.proposed_crn.ne('')).sum()),
            'requested_matches':sum(r.proposed_crn in preference[rid]['choices'] for rid,r in t[t.course.eq(course)].iterrows()),
            'published_gap':pub_spreads.get(course,{}).get(key),
            'physical_gap':physical_spreads.get(course,{}).get(key)} for key,t in plans.items()}
        course_rows.append({'course':course,'sections':len(rows),
            'physical_sections_supported':sum(c in physical_values['department'] for c in rows.index),'plans':values})
    notes=[
      'Same 188 requests / 145 students and frozen model outputs. These are retrospective comparisons, not measured student or staff acceptance.',
      'Strict requested-section fulfillment uses 180 verifiable preferences; eight absent or wrong-course section preferences remain unknown. No single-section or outcome-based preference is invented. This differs from the 128 historical requested-section category labels.',
      'Room sizes stay fixed. A change in load means a different fraction of that physical capacity is used; section published limits and physical room limits are separate.',
      'Paired room comparison: department load is archived section enrollment. For each system, subtract distinct recorded placements for the same 188 requests and add distinct system proposals, holding all other students fixed. This assumes those recorded cohort placements are included in the archived counts; snapshot timing is unverified.',
      'Primary comparison does not assume unrecorded releases of old sections. A separate sensitivity subtracts the system\'s explicit proposed switch releases; negative resulting loads stay flagged and excluded from that sensitivity, never clipped.',
      'The physical-room calculation splits every observed room/day schedule at all meeting boundaries, sums distinct active sections (including other courses sharing the room), and counts each section once per interval. Every required meeting is considered; no lab group-size or pair assumption is used.',
      'Physical balance is the mean within-course spread in the maximum required room utilization of each section. Only courses with complete comparable room evidence for every listed section and at least two sections are included. Published-section balance is reported separately using positive known published limits.',
      'The exact user-confirmed PHIL 200A / 12828 and EECE 499 / 11455 no-fixed-time records are excluded from scheduled room occupancy; this is not extended to other untimed records.',
      'Zero/missing limits, unavailable/conflicting rooms, missing meeting times and unverified archive timing limit conclusions. Physical excess flags describe the recorded/computed inventory and require investigation; they do not establish actual unsafe room use.',
      'A lower imbalance caused by leaving more requests unresolved is not automatically a win. Compare course placements and requested-section fulfillment alongside balance.',
      'Prerequisites were not checked; clashes remain advisory. New sections awaiting details are pending rather than counted as course placements. No registrations, section openings or approvals were executed.'
    ]
    source_files=[*files.values(),ROOT/'last_final_data/allocator data.csv',RUN/'original/sources/resis/meetings.csv',
        RUN/'original/sources/clean/requests.csv',RUN/'original/sources/clean/decisions.csv',ROOT/'last_final_data/other data/request corrections.csv']
    result={'cohort':{'requests':188,'students':145,'courses':len(courses),'known_preferences':len(known)},
        'summary':summary,'updated34_disagreement_breakdown':gap_table,'course_comparison':course_rows,
        'physical_room_intervals':resources,'unsupported_room_sections':{k:sorted(v) for k,v in issues.items() if k in scope.index},
        'scope':{'listed_sections':len(scope),'published_balance_courses':len(pub_spreads),
            'physical_balance_courses':len(physical_spreads),'physical_supported_sections':len(physical_values['department']),
            'physical_room_intervals':len(resources),'physical_rooms':len({r['room'] for r in resources}),
            'excluding_any_overcapacity_physical_courses':len(clean_physical_spreads),
            'release_sensitivity_published_courses':len(release_pub_spreads),'release_sensitivity_physical_courses':len(release_physical_spreads),
            'negative_sensitivity_sections':released['updated-34'][released['updated-34'].lt(0)].index.tolist()},
        'label_evidence_sources':decisions.label_source.value_counts().to_dict(),
        'capacity_reconstruction_issue':{
            'description':'The model replay subtracts all used override holders from archived enrollment, then adds only selected-cohort proposals. The paired comparison instead retains the archived seats of everyone outside the 188 requests.',
            'example_crn':'11421','course':section.loc['11421','course'],
            'archived_enrollment':number(section.loc['11421','enrolled']),
            'all_used_override_holders':number(section.loc['11421','used_override_distinct_students']),
            'old_start_estimate':number(section.loc['11421','estimated_start_enrollment_all_used_overrides']),
            'recorded_cohort_placements':int(dept_counts.get('11421',0)),
            'paired_background':float(enrolled['11421']-dept_counts.get('11421',0)),
            'system_cohort_proposals':int(placement_counts(tables['updated-34'],'proposed_crn').get('11421',0)),
            'paired_load_no_release':float(primary['updated-34']['11421']),
            'paired_load_with_explicit_releases':float(released['updated-34']['11421'])},
        'notes':notes,'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files}}
    (output/'department_comparison.json').write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    (output/'request_review.json').write_text(json.dumps(per_request,indent=2,allow_nan=False),encoding='utf-8')
    # Flat local detail aids independently checking each room and section total.
    secdetail=[]
    for crn,row in scope.iterrows():
        secdetail.append({'crn':crn,'course':row.course,'published_capacity':number(row.published_capacity_used),
            **{name:float(values[crn]) for name,values in primary.items()},
            **{name+'_switch_release':float(values[crn]) for name,values in released.items()},
            'physical_room_evidence_complete':crn in physical_values['department']})
    (output/'section_loads.json').write_text(json.dumps(secdetail,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('cohort','summary','updated34_disagreement_breakdown','scope','unsupported_room_sections')},indent=2))
    return result,per_request,secdetail


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();analyze(args.output)

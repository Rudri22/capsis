"""Build both training and Fall updated inputs, preserving all selected requests."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT/'last-and-final-system'
sys.path[:0] = [str(PROJECT),str(PROJECT/'pr53/web'),str(PROJECT/'replay_model'),str(ROOT/'model')]
from training_sources import load_training_sources
from feasibility_stage import create_checker
from prepare_fall_timetables import ENTRY, MEETING
from updated_inputs import recalculate, check_candidates, audit_records, UPDATED_COLUMNS
from prepare_fall_tree_inputs import digest, validate
from course_identity import merge_course_features, archived_sections, config_digest, CONFIG, GROUPED_COLUMNS


def training_timetables(reference, output):
    enrollments, meetings = [], []
    for (_,student),group in reference.groupby(['Term code','Student pseudonym']):
        row=group.iloc[0]
        text=row['Timetable without identified granted sections']
        if not text:
            if row['Timetable status'] not in ('No schedule in source','No sections remain; completeness unknown') or row['Retained sections'] != '0':
                raise ValueError('Unrecognized empty training timetable')
            continue
        for entry in text.split(' | '):
            match=ENTRY.fullmatch(entry)
            if not match:
                raise ValueError('Unrecognized training timetable entry')
            course,crn,description=match.groups()
            base=dict(term_code=row['Term code'],student=student,course=course,crn=crn)
            enrollments.append(base)
            for piece in description.split('; '):
                m=MEETING.fullmatch(piece)
                if m:
                    days,sh,sm,eh,em=m.groups()
                    start,end=int(sh)*60+int(sm),int(eh)*60+int(em)
                    if end<=start or int(sh)>23 or int(eh)>23 or int(sm)>59 or int(em)>59:
                        raise ValueError('Invalid training meeting time')
                    meetings.append(dict(base,days=days,start_minute=start,end_minute=end))
                elif piece == 'meeting time unavailable':
                    meetings.append(dict(base,days='',start_minute=None,end_minute=None))
                else:
                    raise ValueError('Unrecognized untimed training meeting')
    pd.DataFrame(enrollments).to_csv(output/'schedules_without_granted_sections.csv',index=False)
    pd.DataFrame(meetings).to_csv(output/'meetings_without_granted_sections.csv',index=False)


def requested_choices(requests, options):
    from capsis_model.data import ASKED_AMONG, TYPED_CRN_FIXES
    out={}
    for row in requests.itertuples():
        candidates=options[options.request_id.eq(row.request_id)]
        oid=str(row.requested_crn).removesuffix('.0')
        if row.request_id in TYPED_CRN_FIXES:
            old,new=TYPED_CRN_FIXES[row.request_id]
            if oid==old:
                oid=new
        if len(candidates)==1:
            # Existing branch policy: a course request with one listed section
            # identifies that section; never used to infer a student's identity.
            out[row.request_id]=candidates.option_id.tolist()
        elif oid in set(candidates.option_id):
            out[row.request_id]=[oid]
        elif re.fullmatch(r'all\s+sec(?:tions?)?\.?',str(getattr(row,'requested_crn_raw','')).strip(),flags=re.I):
            out[row.request_id]=candidates.option_id.tolist()
        elif len(set(re.findall(r'(?<!\d)\d{5}(?!\d)',str(getattr(row,'requested_crn_raw','')))) & set(candidates.option_id))>1:
            out[row.request_id]=sorted(set(re.findall(r'(?<!\d)\d{5}(?!\d)',str(row.requested_crn_raw))) & set(candidates.option_id))
        elif row.request_id in ASKED_AMONG:
            kind,what=ASKED_AMONG[row.request_id]
            if kind=='crns':pick=candidates.option_id.isin([str(x) for x in what])
            elif kind=='days':pick=candidates.days.eq(what)
            elif kind=='days_has':pick=candidates.days.astype(str).str.contains(what,regex=False)
            elif kind=='any':pick=pd.Series(True,index=candidates.index)
            else:raise ValueError('Unknown approved preference selector')
            out[row.request_id]=candidates.loc[pick,'option_id'].tolist()
    return out


def prepare(root,run,output):
    root,run,output=(Path(p).resolve() for p in (root,run,output))
    if output.exists():raise ValueError('Choose a new updated-input output directory')
    validate(root,run/'sources/clean',run/'last_final')
    feature_manifest=json.loads((run/'features/manifest.json').read_text())
    for name,expected in feature_manifest['outputs'].items():
        if digest(run/'features'/name)!=expected:raise ValueError('Fall feature source changed')
    tables,matching=load_training_sources(root)
    output.mkdir(parents=True,exist_ok=False)
    clean=output/'training_sources';clean.mkdir()
    for name in next(iter(tables.values())):
        combined=pd.concat([t[name] for t in tables.values()],ignore_index=True)
        combined.to_csv(clean/f'{name}.csv',index=False)
    history=output/'training_timetables';history.mkdir()
    ref=pd.read_csv(root/'last_final_data/training data time tables.csv',dtype=str,keep_default_na=False)
    training_timetables(ref,history)
    original=pd.read_csv(root/'last_final_data/34 input clean data.csv',dtype={'request_id':str,'student':str}).set_index('request_id')
    requests=pd.read_csv(clean/'requests.csv',dtype=str,keep_default_na=False)
    sections=pd.read_csv(clean/'sections.csv',dtype=str,keep_default_na=False)
    # Reuse the branch's retrospective exclusion of sections opened after the
    # forms. This requires later records and is disclosed in the run metadata.
    from capsis_model.cleaning import opened_after_form
    from capsis_model.data import staff_opened_sections, form_only_sections
    dec=pd.read_csv(clean/'decisions.csv',dtype=str,keep_default_na=False)
    dec=dec.merge(requests[['request_id','term_code']],on='request_id',validate='one_to_one')
    resis=pd.read_csv(run/'sources/resis/sections.csv',dtype=str,keep_default_na=False)
    overrides=pd.read_csv(clean/'overrides.csv',dtype=str,keep_default_na=False)
    dec=opened_after_form(dec,requests,resis,overrides)
    opened=staff_opened_sections(dec,requests)
    excluded=opened | form_only_sections(sections)
    pairs=[]
    for row in original.itertuples():
        candidates=sections[sections.term_code.eq(str(row.term_code)) & sections.course.eq(row.course)]
        for s in candidates.itertuples():
            if (int(s.term_code),s.crn) not in excluded:
                pairs.append(dict(request_id=row.Index,option_id=s.crn,term_code=s.term_code,days=s.days))
    candidates=pd.DataFrame(pairs).drop_duplicates(['request_id','option_id'])
    counts=candidates.groupby('request_id').size().reindex(original.index)
    if counts.ne(original.sections_of_course).any():
        mismatches=counts.index[counts.ne(original.sections_of_course)].tolist()
        raise ValueError(f'Candidate inventory differs from approved counts for {len(mismatches)} requests: {mismatches[:8]}')
    candidates.to_csv(output/'training_candidates.csv',index=False)
    checker=create_checker(clean,confirmed_fall_dir=run/'last_final',historical_dir=history)
    checks=check_candidates(checker,candidates)
    choices=requested_choices(requests[requests.request_id.isin(original.index)],candidates)
    train=recalculate(original,candidates,checks,choices)
    inventory=archived_sections(root)
    train,training_course_groups=merge_course_features(train,requests,inventory)
    train.to_pickle(output/'training_updated.pkl')
    (output/'training_checks.json').write_text(json.dumps(audit_records(checks),indent=2),encoding='utf-8')
    fall=pd.read_pickle(run/'features/fall_tree_inputs.pkl')
    frame=pd.read_pickle(run/'features/fall_option_frame.pkl')
    options=frame[~frame.is_new_section_option.astype(bool)][['request_id','option_id','term_code','days']].drop_duplicates(['request_id','option_id'])
    fall_checker=create_checker(run/'sources/clean',confirmed_fall_dir=run/'last_final')
    fall_checks=check_candidates(fall_checker,options)
    fall_requests=pd.read_csv(run/'sources/clean/requests.csv',dtype=str,keep_default_na=False)
    updated=recalculate(fall,options,fall_checks,requested_choices(fall_requests,options))
    updated,fall_course_groups=merge_course_features(updated,fall_requests,inventory)
    updated.to_pickle(output/'fall_updated.pkl')
    (output/'fall_checks.json').write_text(json.dumps(audit_records(fall_checks),indent=2),encoding='utf-8')
    unresolved=[rid for term in matching.values() for rid in term['unresolved_request_ids']]
    def changes(a,b):
        return {c:int((~(a[c].eq(b[c]) | (a[c].isna() & b[c].isna()))).sum()) for c in (*UPDATED_COLUMNS,*GROUPED_COLUMNS)}
    def stats(checked):
        from collections import Counter
        c=Counter(f'{r.rule}_{r.status}' for rules in checked.values() for r in rules)
        return dict(options=len(checked),hard_failed_options=sum(any(r.status=='FAIL' for r in rules) for rules in checked.values()),rules=dict(c))
    report=dict(training_requests=len(train),fall_requests=len(updated),matched_training_requests=930-len(unresolved),
        unresolved_source_identities=unresolved,matching=matching,updated_columns=list(UPDATED_COLUMNS)+list(GROUPED_COLUMNS),
        course_groups_sha256=config_digest(),course_groups=dict(training=training_course_groups,fall=fall_course_groups),
        training_changes=changes(original,train),fall_changes=changes(fall,updated),
        training_checks=stats(checks),fall_checks=stats(fall_checks),
        note='Retrospective. All 930/188 requests retained. Only the clash inputs and three explicitly confirmed shared-course aggregates change. Registration-code-specific inputs and limits stay separate. Unresolved identities and missing evidence remain unknown. R3 off, R5 warn.',
        inputs={str(p.relative_to(root)):digest(p) for p in [root/'last_final_data/34 input clean data.csv',root/'last_final_data/training data time tables.csv',root/'last_final_data/real department data.zip',CONFIG,root/'last_final_data/other data/resis source tables.zip']},
        fall_feature_manifest_sha256=digest(run/'features/manifest.json'))
    report['outputs']={name:digest(output/name) for name in ['training_updated.pkl','fall_updated.pkl','training_checks.json','fall_checks.json','training_candidates.csv','training_sources/requests.csv']}
    (output/'manifest.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('matching','inputs','outputs')},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    prepare(ROOT,a.run,a.output)

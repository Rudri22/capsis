import json,sys,re
from pathlib import Path
import pandas as pd
root=Path(__file__).resolve().parent/'capsis'
run=root/'local-output/final-comparison'
read=lambda p:pd.read_csv(p,dtype=str,keep_default_na=False)
req=read(run/'original/sources/clean/requests.csv').set_index('request_id')
dep=read(run/'original/sources/clean/decisions.csv').set_index('request_id')
en=read(run/'original/last_final/fall_user_request_time_enrollments.csv')
final=read(run/'original/sources/clean/enrollments.csv')
base=read(run/'updated/results/fall_34_system_results.csv').set_index('request_id')
s=read(root/'last_final_data/allocator data.csv');s=s[s.term_code.eq('202710')].set_index('crn')
courses=set(base.course)
held={rid:set(en[en.student.eq(r.student)&en.course.eq(r.course)].crn) for rid,r in base.iterrows()}
placed=base[base.recorded_placed_crn.ne('') & base.recorded_outcome.str.startswith('placed')]
print('department',json.dumps({'placements':len(placed),'category_counts':base.recorded_tree_label.value_counts().to_dict(),'held_course_requests':sum(bool(x) for x in held.values()),'placed_already_in_held':[(rid,r.recorded_placed_crn) for rid,r in placed.iterrows() if r.recorded_placed_crn in held[rid]],'nonplaced_held':[(rid,r.course,len(held[rid])) for rid,r in base.iterrows() if rid not in placed.index and held[rid]],'placed_crn_not_inventory':[(rid,r.recorded_placed_crn) for rid,r in placed.iterrows() if r.recorded_placed_crn not in s.index],'label_sources':dep.loc[base.index].label_source.value_counts().to_dict()},indent=2))
scope=s[s.course.isin(courses)].copy()
print('inventory',json.dumps({'courses':len(courses),'sections':len(scope),'zero_published':int(pd.to_numeric(scope.published_capacity_used).eq(0).sum()),'negative_start':scope[pd.to_numeric(scope.estimated_start_enrollment_all_used_overrides).lt(0)].index.tolist()},indent=2))
corrections=set(read(root/'last_final_data/other data/request corrections.csv').request_id)
preferences={}
for rid,row in req.loc[base.index].iterrows():
 raw=row.requested_crn_raw.strip()
 valid=set(s[s.course.isin({row.course,row.cross_listed_as})].index)
 if rid in corrections:choice={row.requested_crn}&valid;kind='corrected explicit CRN'
 elif re.fullmatch(r'all\s+sec(?:tions?)?\.?',raw,flags=re.I):choice=valid;kind='any section'
 else:choice=(set(re.findall(r'(?<!\d)\d{5}(?!\d)',raw))|({row.requested_crn} if row.requested_crn else set()))&valid;kind='explicit CRN' if choice else 'unknown'
 preferences[rid]=choice
print('preferences',json.dumps({'known':sum(bool(x) for x in preferences.values()),'department_acceptable_section':sum(row.recorded_placed_crn in preferences[rid] for rid,row in base.iterrows()),'unknown':[(rid,req.loc[rid,'course'],req.loc[rid,'requested_crn_raw']) for rid,v in preferences.items() if not v]},indent=2))
depadd=placed.recorded_placed_crn.value_counts().reindex(s.index,fill_value=0)
background=pd.to_numeric(s.enrolled)-depadd
print('negative_paired_background',background[background.lt(0)].to_dict())
print('DEPARTMENT COURSE DISAGREEMENT',json.dumps([{'request':rid,'requested_course':r.course,'placed_crn':r.recorded_placed_crn,'inventory_course':s.loc[r.recorded_placed_crn,'course'],'source_course':req.loc[rid,'course'],'cross_listed':req.loc[rid,'cross_listed_as']} for rid,r in placed.iterrows() if s.loc[r.recorded_placed_crn,'course'] not in {r.course,req.loc[rid,'cross_listed_as']}],indent=2))
for name,path in [('original34',run/'original/last_final/fall_34_system_results.csv'),('original11',run/'original/last_final/fall_11_system_results.csv'),('updated34',run/'updated/results/fall_34_system_results.csv'),('updated11',run/'updated/results/fall_11_system_results.csv')]:
 t=read(path).set_index('request_id');gap=t.tree_prediction.ne(t.recorded_tree_label)
 print('satisfaction',name,json.dumps({'acceptable_requested_section':sum(row.proposed_crn in preferences[rid] for rid,row in t.iterrows()),'department_no_place_system_place':sum(row.proposed_crn!='' and row.recorded_outcome=='rejected' for rid,row in t.iterrows()),'requested_section_gains':sum(row.proposed_crn in preferences[rid] and row.recorded_placed_crn not in preferences[rid] for rid,row in t.iterrows()),'requested_section_losses':sum(row.proposed_crn not in preferences[rid] and row.recorded_placed_crn in preferences[rid] for rid,row in t.iterrows()),'gaps_requested_gains':sum(row.proposed_crn in preferences[rid] and row.recorded_placed_crn not in preferences[rid] for rid,row in t[gap].iterrows())},indent=2))
 print(name,json.dumps({'mismatch':int(gap.sum()),'gap_cross':t[gap].groupby(['recorded_tree_label','tree_prediction']).size().to_dict().__str__(),'proposals_in_gap':int(t[gap].proposed_crn.ne('').sum()),'dept_placed_in_gap':int(t[gap].recorded_outcome.str.startswith('placed').sum()),'suggestions':int(t.proposed_crn.ne('').sum()),'held_without_proposal':int(sum(not row.proposed_crn and bool(held[rid]) for rid,row in t.iterrows())),'new_course_gains':int((t.recorded_outcome.eq('rejected')&t.proposed_crn.ne('')).sum()),'department_placed_system_pending':int((t.recorded_outcome.str.startswith('placed')&t.proposed_crn.eq('')).sum())},indent=2))
dept_switch=[]
for rid,row in placed.iterrows():
 if len(held[rid])==1 and row.recorded_placed_crn not in held[rid]:
  old=next(iter(held[rid]));later=set(final[final.student.eq(row.student)&final.course.eq(row.course)].crn)
  dept_switch.append({'request':rid,'old':old,'new':row.recorded_placed_crn,'later_crns':sorted(later),'old_observed_later':old in later})
print('department_switch_evidence',json.dumps(dept_switch,indent=2))

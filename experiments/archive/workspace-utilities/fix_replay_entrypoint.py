from pathlib import Path

path=Path(__file__).resolve().parent/'capsis/last-and-final-system/run_prepared_fall.py'
source=path.read_text(encoding='utf-8')
begin=source.index('resources={}; section_evidence={}; missing_reasons={}\n')
end=source.index("checker=create_checker(source/'clean',confirmed_fall_dir=data)",begin)
replacement='''resources={}; section_evidence={}; missing_reasons={}
from replay_capacity import cohort_snapshot,room_inventory,verify_proposals,CAPACITY_BASIS
capacity_snapshot,capacity_info=cohort_snapshot(sections,req,dec,table.index,term)
capacity_snapshot.to_csv(results_output/'capacity_snapshot.csv',index=False)
room_limits,rooms_by_section,room_issues=room_inventory(meet,capacity_snapshot,read(project/'fall_no_fixed_meetings.csv'))
(results_output/'room_resource_inventory.json').write_text(json.dumps(room_limits,indent=2),encoding='utf-8')
capacity_info.update(snapshot_sha256=digest(results_output/'capacity_snapshot.csv'),
 room_inventory_sha256=digest(results_output/'room_resource_inventory.json'),
 allocator_input_sha256=digest(root/'last_final_data/allocator data.csv'),
 selected_recorded_outcomes_sha256=digest(source/'clean/decisions.csv'))

def starting(crn):
 if crn not in capacity_snapshot.index or capacity_snapshot.loc[crn,'status']!='usable_conditional_reconstruction':return None
 return num(capacity_snapshot.loc[crn,'protected_background'])

def section_resource(crn):
 if crn in section_evidence or crn in missing_reasons:return
 problems=[]
 if crn not in sections.index:
  missing_reasons[crn]='Section missing from archived RESIS capacity table';return
 s=sections.loc[crn];cap=num(s.published_capacity_used);start=starting(crn)
 if cap is None or cap<=0:problems.append('published capacity missing or zero')
 if start is None or start<0:problems.append('background occupancy unresolved; original negative estimates remain flagged')
 if crn in room_issues:problems.append(room_issues[crn])
 roomkeys=[];evidence=[]
 for key in rooms_by_section.get(crn,[]):
  room=room_limits[key];remaining=room['remaining']
  resources[key]=Resource(remaining=remaining);roomkeys.append(key);evidence.append(RoomEvidence(key,remaining))
 if not roomkeys:problems.append('no complete room resources')
 if problems:
  missing_reasons[crn]='; '.join(sorted(set(problems)));return
 section_key='section:'+crn
 resources[section_key]=Resource(remaining=max(0,cap-start),balance_group=str(s.course),occupied=start,capacity=cap)
 section_evidence[crn]=(section_key,list(dict.fromkeys(roomkeys)),SeatEvidence(cap,start,tuple(evidence)))

'''
source=source[:begin]+replacement+source[end:]
anchor=" proposals={o['request_id']:o for o in result['proposals']};"
assert source.count(anchor)==1
audit=''' capacity_audit=verify_proposals(result['proposals'],capacity_snapshot,room_limits,rooms_by_section)
 scenario_audit=verify_proposals(result['historical_expansion_scenario']['proposals'],capacity_snapshot,room_limits,rooms_by_section)
 (results_output/f'capacity_audit_{model}.json').write_text(json.dumps({'main':capacity_audit,'historical_expansion_scenario':scenario_audit},indent=2),encoding='utf-8')
'''
source=source.replace(anchor,audit+anchor)
old="report={'cohort':'188 selected requests; 202710-0185 excluded','warning':'Retrospective evaluation: test data previously examined. Negative estimates remain review. No actual registrations changed.',"
new="report={'cohort':'188 selected requests; 202710-0185 excluded','warning':'Conditional retrospective replay: selected placements are assumed included in the archive; noncohort seats are protected. No actual registrations changed.','capacity_basis':CAPACITY_BASIS,'capacity_reconciliation':capacity_info,"
assert source.count(old)==1
source=source.replace(old,new)
compile(source,str(path),'exec')
path.write_text(source,encoding='utf-8',newline='\n')
print('Updated local replay capacity reconciliation and post-allocation checks.')

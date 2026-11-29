"""Run approved PR #53 non-allocating checks on all training candidates."""
from pathlib import Path
import json,sys
from collections import Counter
root=Path(__file__).resolve().parent.parent; private=root/'work/fall_private'; project=Path(__file__).resolve().parent
sys.path[:0]=[str(project/'pr53/web'),str(private/'pinned/model'),str(private/'pinned/pipeline'),str(project)]
from feasibility_stage import create_checker
import capsis_allocation  # load the pinned PR #53 engine before model imports
from capsis_model import trees

source=private/'sources'
frame,dec=trees.load_frame(str(source/'clean'),str(source/'resis'),str(source/'request_time'),department=True)
train=trees.request_table(frame,dec); assert len(train)==930
checker=create_checker(source/'clean',confirmed_fall_dir=private/'last_final',historical_dir=source/'request_time')
original_request=checker.request
cache={}
def cached_request(request_id):
 key=str(request_id)
 if key not in cache:cache[key]=original_request(request_id)
 return cache[key]
checker.request=cached_request
options=frame[frame.request_id.isin(train.index)&~frame.is_new_section_option.astype(bool)][['request_id','option_id','term_code']].drop_duplicates()
stats=Counter(); fails=[]
for row in options.itertuples(index=False):
 checks=checker.check(str(row.request_id),str(row.option_id),stop_on_fail=False)
 bad=[x.rule for x in checks if x.status=='FAIL']; stats['options']+=1;stats['hard_failures']+=bool(bad);stats['warnings']+=any(x.status=='WARN' for x in checks)
 if bad:fails.append({'request_id':str(row.request_id),'option_id':str(row.option_id),'rules':bad})
 if stats['options']%500==0:print('checked',stats['options'],flush=True)
out={'training_requests':len(train),'stats':dict(stats),'hard_failures':fails,'notes':'PR53 R3 off, R5 warn; training schedules are partial reconstructions, missing schedules remain unknown. No placement before tree.'}
(private/'last_final/training_precheck_audit.json').write_text(json.dumps(out,indent=2),encoding='utf8')
print(json.dumps(out,indent=2),flush=True)

"""Audit the exact updated-34 versus constant-category allocation difference."""
from pathlib import Path
import hashlib
import html
import json
import pandas as pd

BASE=Path(__file__).resolve().parent.parent
ROOT=BASE/'work/capsis'
old=ROOT/'local-output/capacity-corrected/updated'
new=ROOT/'local-output/tree-improvement/allocator-baseline/results'
read=lambda p:pd.read_csv(p,dtype=str,keep_default_na=False)
a=read(old/'fall_34_system_results.csv').set_index('request_id')
b=read(new/'fall_34_system_results.csv').set_index('request_id')
assert a.index.equals(b.index) and len(a)==188
assert a[['student','course','requested_crn','recorded_outcome','recorded_placed_crn']].equals(b[['student','course','requested_crn','recorded_outcome','recorded_placed_crn']])
ra=json.loads((old/'fall_final_system_replay.json').read_text())
rb=json.loads((new/'fall_final_system_replay.json').read_text())
fields=('snapshot_sha256','room_inventory_sha256','allocator_input_sha256','selected_recorded_outcomes_sha256')
assert all(ra['capacity_reconciliation'][f]==rb['capacity_reconciliation'][f] for f in fields)
assert (old/'capacity_snapshot.csv').read_bytes()==(new/'capacity_snapshot.csv').read_bytes()
assert (old/'room_resource_inventory.json').read_bytes()==(new/'room_resource_inventory.json').read_bytes()
gained=a.proposed_crn.eq('')&b.proposed_crn.ne('')
lost=a.proposed_crn.ne('')&b.proposed_crn.eq('')
moved=a.proposed_crn.ne('')&b.proposed_crn.ne('')&a.proposed_crn.ne(b.proposed_crn)
assert gained.sum()==13 and lost.sum()==0 and moved.sum()==9
assert a[gained].tree_prediction.eq('rejected').all()
assert a[gained].recorded_outcome.str.startswith('placed').all()
for folder in (old,new):
    audit=json.loads((folder/'capacity_audit_34.json').read_text())
    assert audit['main']['additional_room_capacity_violations']==0
summary={'requests':188,'new_suggestions':13,'previously_suggested_requests_losing_suggestion':0,
    'existing_suggestions_with_different_crn':9,'total_changed_requests_for_review':22,
    'new_suggestions_original_tree_category':{'rejected':13},
    'new_suggestions_department_category':a[gained].recorded_tree_label.value_counts().to_dict(),
    'all_13_department_previously_placed':True,
    'same_capacity_snapshot':True,'same_room_resources':True,
    'what_this_establishes':'In this frozen replay, the learned category layer routed 13 requests to staff review instead of offering a concrete section; the constant-category comparator supplies sections under the same recorded resource constraints.',
    'what_this_does_not_establish':'The extra suggestions are approved, current eligibility is known, the department should remove review, or future performance will improve.',
    'review_policy_caveat':'The comparator replaces all learned categories, including rejection/new-section review triggers. The extra 13 must retain their original staff-review requirement in any advisory implementation.',
    'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [old/'fall_34_system_results.csv',new/'fall_34_system_results.csv',old/'capacity_snapshot.csv',old/'room_resource_inventory.json']}}
rows=''
esc=lambda v:html.escape(str(v))
for kind,mask in [('13 additional suggestions — original staff review remains required',gained),('9 changed section suggestions — inspect the joint plan',moved)]:
    rows+=f'<tr><th colspan="6">{esc(kind)}</th></tr>'
    for rid,r in a[mask].iterrows():
        other=b.loc[rid]
        rows+='<tr>'+''.join('<td>'+esc(v)+'</td>' for v in [rid+' / '+r.course,r.tree_prediction,r.proposed_crn or 'No concrete section; staff review',other.proposed_crn,r.recorded_tree_label+' / '+r.recorded_placed_crn,r.staff_review or 'Previously had a suggestion'])+'</tr>'
page=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS routing evidence</title><style>body{{font:16px system-ui,sans-serif;color:#20393e;background:#f6f9f9;max-width:1250px;padding:24px;margin:auto}}h1,h2{{color:#0d6269}}table{{border-collapse:collapse;background:white;width:100%}}td,th{{padding:12px;border:1px solid #d4dfe1;text-align:left;vertical-align:top}}.notice{{padding:18px;background:#fff0d0}}.scroll{{overflow:auto}}</style><h1>What the routing comparison establishes</h1><p>Current updated 34-input system versus an explicitly experimental constant-category comparator, on the same 188 Fall requests.</p><ul><li>The capacity snapshot and physical-room resources match byte for byte.</li><li>13 requests gain a concrete section suggestion.</li><li>No previously suggested request loses a suggestion; nine receive a different CRN.</li><li>All 13 additional requests had a tree rejection prediction and were sent for staff review.</li><li>The department recorded placing all 13: 12 in the requested-section category and one in another section.</li></ul><p class="notice"><b>This establishes a routing effect in the local replay, not approval of the extra suggestions.</b> The comparator changes learned categories and therefore their review triggers. In an advisory implementation, these 13 must remain flagged for staff approval. Preserving review is part of the approved policy.</p><h2>What would establish practical improvement?</h2><ol><li>Freeze the model, requests, constraints and evaluation rules.</li><li>Compare current routing with an advisory version that shows possible sections while preserving rejection/new-section review flags.</li><li>Have department staff review the 13 added suggestions and nine redistributed cases together as joint plans, without knowing which method produced each plan.</li><li>Count only accepted suggestions, and rerun room constraints after any staff edits. Measure course fulfillment, preferred sections, review work and room balance.</li><li>Repeat on a new registration batch with evidence captured before department decisions. The current Fall cases have already been examined.</li></ol><p>Success would mean more accepted course/preferred-section outcomes with the agreed balance and capacity requirements. Tradeoffs must be agreed beforehand. A higher raw suggestion count alone is insufficient.</p><h2>The 22 changed requests to review</h2><div class="scroll"><table><thead><tr><th>Request / course</th><th>Original tree category</th><th>Current suggestion</th><th>Comparator suggestion</th><th>Recorded department outcome / CRN</th><th>Current explanation</th></tr></thead><tbody>{rows}</tbody></table></div><p>This private report uses request IDs rather than original student identities. All figures remain conditional on historical archive timing and completeness. No model, staff-review policy or registration was changed by this audit.</p></html>'''
out=BASE/'outputs'
(out/'CAP-SIS-routing-evidence.html').write_text(page,encoding='utf-8')
(out/'CAP-SIS-routing-evidence.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
print(json.dumps(summary,indent=2))

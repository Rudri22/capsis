"""Publish a private, self-contained record of successful and failed experiments."""
from pathlib import Path
import difflib
import hashlib
import html
import json
import shutil
import subprocess
import zipfile

BASE=Path(__file__).resolve().parent.parent
ROOT=BASE/'work/capsis'
STUDY=ROOT/'local-output/tree-improvement'
OUT=BASE/'outputs'
esc=lambda v:html.escape(str(v))


def render():
    data=json.loads((STUDY/'study_summary.json').read_text())
    cases=json.loads((STUDY/'changed_requests.json').read_text())
    summary=data['summary']
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    keys=['baseline/updated-34','grouped-tuned/updated-34','temporal-tuned/updated-34','allocator-only/original-34']
    labels=['Current\nupdated 34','Grouped\ntuning','Earlier-to-later\ntuning','Constant-category\ncomparator']
    fig,axes=plt.subplots(1,2,figsize=(13.8,5.2),layout='constrained')
    fig.set_facecolor('#f6f9f9');x=np.arange(4)
    bars=axes[0].bar(x,[summary[k]['tree_metrics']['accuracy']*100 for k in keys],color=['#156f77','#ad6c50','#ad6c50','#667c83'])
    axes[0].bar_label(bars,labels=[f'{summary[k]["tree_metrics"]["accuracy"]:.1%}' for k in keys],padding=4)
    axes[0].set_ylim(0,100);axes[0].set_title('Fall category agreement',loc='left',weight='bold');axes[0].set_ylabel('Percent of 188 requests')
    a=axes[1].bar(x-.18,[summary[k]['proposals'] for k in keys],width=.36,color='#156f77',label='Course suggestions')
    b=axes[1].bar(x+.18,[summary[k]['verifiable_requested_sections'] for k in keys],width=.36,color='#d59227',label='Verified preferred sections')
    axes[1].bar_label(a,padding=3);axes[1].bar_label(b,padding=3);axes[1].set_ylim(0,195);axes[1].legend(frameon=False,fontsize=9)
    axes[1].set_title('Full system with corrected capacity counts',loc='left',weight='bold');axes[1].set_ylabel('Requests')
    for axis in axes:
        axis.set_xticks(x,labels);axis.spines[['top','right']].set_visible(False);axis.grid(axis='y',alpha=.15);axis.set_axisbelow(True)
    fig.suptitle('Training improvements did not reliably transfer to Fall',fontsize=18,weight='bold',x=.01,ha='left')
    fig.supxlabel('Both tuning methods selected parameters using training terms only. Fall was previously inspected; the comparator is a diagnostic, not an approved replacement.',fontsize=9)
    fig.savefig(OUT/'CAP-SIS-training-study.png',dpi=180);fig.savefig(OUT/'CAP-SIS-training-study.svg');plt.close(fig)
    svg=(OUT/'CAP-SIS-training-study.svg').read_text();svg=svg[svg.index('<svg'):]
    rows=''
    for key,v in summary.items():
        params=v.get('parameters',{})
        metrics=v.get('tree_metrics')
        cells=[key,('—' if metrics is None else f'{metrics["correct"]}/188 ({metrics["accuracy"]:.1%})'),
            str(v['proposals']),str(v['verifiable_requested_sections']),str(v['staff_review'] if v['staff_review'] is not None else '—'),
            f'{v["physical_room_gap"]*100:.2f} pp',('—' if metrics is None else str(metrics['erroneous_rejections'])),
            esc(json.dumps(params)) if params else 'Recorded outcomes']
        rows+='<tr>'+''.join('<td>'+str(c)+'</td>' for c in cells)+'</tr>'
    nested=''
    for key,v in data['nested_training_results'].items():
        a,b=v['baseline'],v['candidate']
        nested+=f'<tr><th>{esc(key)}</th><td>{a["correct"]}/930 ({a["accuracy"]:.1%}) → {b["correct"]}/930 ({b["accuracy"]:.1%})</td><td>{a["macro_f1"]:.3f} → {b["macro_f1"]:.3f}</td><td>{a["erroneous_rejections"]} → {b["erroneous_rejections"]}</td><td>{"Passed" if v["gate_passed"] else "Failed: more erroneous rejections"}</td></tr>'
    forward=''
    for key,checks in data['forward_audit']['evaluations'].items():
        for check in checks:
            a,b=check['baseline']['metrics'],check['candidate']['metrics']
            forward+=f'<tr><th>{esc(key)}</th><td>{check["validation_term"]}</td><td>{check["training_requests_after_student_purge"]}</td><td>{check["validation_requests"]}</td><td>{a["accuracy"]:.1%}</td><td>{b["accuracy"]:.1%}</td></tr>'
    case_rows=''
    for r in cases:
        case_rows+=f'<tr data-phase="{r["phase"]}" data-configuration="{r["configuration"]}" data-changed="{str(r["changed"]).lower()}"><th>{esc(r["request_id"])}<br>{esc(r["course"])}<br><small>{esc(r["student"])}</small></th><td>{esc(r["department_category"])}</td><td>{esc(r["baseline_tree_prediction"])}<br>CRN {esc(r["baseline_proposed_crn"] or "—")}<br>{esc(r["baseline_staff_review"])}</td><td>{esc(r["candidate_tree_prediction"])}<br>CRN {esc(r["candidate_proposed_crn"] or "—")}<br>{esc(r["candidate_staff_review"])}</td></tr>'
    text=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS training study</title><style>body{{font:16px system-ui,sans-serif;color:#20383e;background:#f6f9f9;max-width:1500px;margin:32px auto;padding:0 24px}}h1,h2{{color:#0c6169}}table{{border-collapse:collapse;width:100%;background:white;margin:18px 0}}th,td{{padding:12px;text-align:left;border:1px solid #d4dfe1;vertical-align:top}}thead{{background:#e2f0f0}}small{{color:#536a70}}.notice{{background:#fff0d0;padding:18px;border-left:5px solid #b87513}}.scroll{{overflow:auto}}svg{{max-width:100%;height:auto}}input,select{{font:inherit;margin:6px;padding:9px}}summary{{cursor:pointer;font-weight:600;margin:20px 0}}</style>
    <h1>CAP-SIS: the next model-improvement study</h1><p>The seat-counting fix remains in place. This study tests the next issue: weak category recognition and rejection routing, while preserving approved features, labels, PR #53 and staff-review policies.</p>
    <p class="notice"><b>No replacement model was adopted.</b> Larger/tuned trees scored better on mixed training folds but did not reliably transfer to Fall. An earlier-to-later training selection method also failed to produce a clear overall replacement. All experiments, including unsuccessful ones, are recorded here.</p>{svg}
    <h2>What improved, and what did not</h2><p>The grouped-tuned original 34-input candidate increases course suggestions from 146 to 155 and reduces the physical-room gap from 20.70 to 20.27 points. However, verifiable preferred-section matches fall from 107 to 93, and Fall category agreement falls from 56.9% to 50.0%. It recognizes 10 of 46 recorded alternative-section cases versus the baseline's zero, while introducing mistakes elsewhere. This is a tradeoff, not a universal improvement.</p>
    <p>The constant-category comparator produces 163 suggestions and 120 verifiable preferred-section matches, versus 150 and 111 for the current updated 34-input tree. Its physical-room gap is 20.56 versus 20.70 points. It uses the same constrained allocator but bypasses learned category routing. These extra suggestions have not been validated by staff; unknown eligibility and historical capacity assumptions remain. It must not be used as permission to drop the approved tree or bypass review.</p>
    <h2>Full results on the same 188 Fall requests</h2><p>“Baseline” means the approved fitted trees replayed after the capacity fix. “Grouped-tuned” is phase 1; “temporal-tuned” is phase 2. Requested-section counts use the same 180 verifiable preferences. Physical-room gaps use the same recorded 23-course comparison; lower is more even. Erroneous rejection predictions are relative to recorded department labels, not verified judgments of real eligibility. Pending reviews are not final rejections.</p><div class="scroll"><table><thead><tr><th>Configuration</th><th>Category matches</th><th>Course suggestions</th><th>Preferred sections</th><th>Staff reviews</th><th>Physical-room gap</th><th>Erroneous rejection predictions</th><th>Parameters</th></tr></thead><tbody>{rows}</tbody></table></div>
    <h2>Training-only selection and its independent outer check</h2><p>Phase 1 tested 144 settings per input schema/version: depth, leaf size, class weighting and the new-section decision threshold. The original baseline is included. Each inner selection maximizes equal-category F1 subject to no worse overall accuracy and no more erroneous rejections than its baseline. An outer student-grouped fold is never used to choose that fold's parameters. Encoders and class weights are fitted only on its training portion. Three procedures passed the outer guardrails; updated 34 failed because erroneous rejections increased by one.</p><table><thead><tr><th>Input version</th><th>Held-out training accuracy: baseline → tuning</th><th>Macro F1</th><th>Erroneous rejections</th><th>Outer guardrails</th></tr></thead><tbody>{nested}</tbody></table>
    <h2>Transfer across training semesters</h2><p>For each check, students appearing in the later validation term are removed from the earlier training subset. Parameters are chosen within earlier data, then evaluated on the later term. Training samples are smaller (121 or 441 requests), so these are robustness diagnostics. The inconsistent results motivated phase 2, which selects settings using these chronological training-term development splits. Its selection scores are not independent test estimates. No Fall parameters were selected from Fall labels.</p><table><thead><tr><th>Version</th><th>Later validation term</th><th>Earlier training rows after student purge</th><th>Later validation rows</th><th>Baseline accuracy</th><th>Grouped tuning accuracy</th></tr></thead><tbody>{forward}</tbody></table>
    <h2>Inspect changes to individual requests</h2><p>These private details are research proposals. The comparator sends every case to the allocator as requested-section category; it does not establish that the student is eligible or that staff would approve the suggestion.</p><select id="phase" aria-label="Experiment"><option value="grouped-tuned">Grouped tuning</option><option value="temporal-tuned">Earlier-to-later tuning</option><option value="allocator-only">Constant-category comparator</option></select><select id="configuration" aria-label="Inputs"><option value="updated-34">Updated 34</option><option value="updated-11">Updated 11</option><option value="original-34">Original 34</option><option value="original-11">Original 11</option></select><select id="mode" aria-label="Filter"><option value="changed">Changed requests</option><option value="all">All requests</option></select><input id="search" aria-label="Search requests" placeholder="Request ID, course or CRN"><span id="count"></span><div class="scroll"><table id="cases"><thead><tr><th>Request</th><th>Recorded department category</th><th>Current baseline</th><th>Experimental candidate</th></tr></thead><tbody>{case_rows}</tbody></table></div>
    <h2>Decision and remaining work</h2><p>Keep the approved baselines available. Tuning alone has not established a better overall system. The next design question is whether the learned category should guide or unnecessarily restrict the allocator. Any advisory-role experiment must preserve staff review for rejection/new-section cases, all resource constraints, and explicit handling of unknown evidence. More reliable request-time occupancy and verified departmental reasons are needed before a live-performance claim.</p>
    <details><summary>Limits and evidence</summary><ul>{''.join('<li>'+esc(n)+'</li>' for n in data['notes'])}</ul><p>All replay and historical-expansion plans passed the same post-allocation room accounting checks with zero additional modeled room-capacity violations. Existing recorded excesses and unknown snapshot timing remain flagged. No actual registration or inference default was changed. No generated student-level results were committed.</p><p>Methods: <a href="https://scikit-learn.org/1.6/modules/generated/sklearn.tree.DecisionTreeClassifier.html">Decision tree parameters</a>; <a href="https://scikit-learn.org/1.6/modules/generated/sklearn.model_selection.StratifiedGroupKFold.html">student-grouped validation</a>; <a href="https://scikit-learn.org/1.6/modules/model_evaluation.html#balanced-accuracy-score">category-aware evaluation</a>.</p></details>
    <script>function update(){{let phase=document.getElementById('phase').value,config=document.getElementById('configuration');if(phase==='allocator-only'){{config.value='original-34';config.disabled=true}}else config.disabled=false;let q=document.getElementById('search').value.toLowerCase(),mode=document.getElementById('mode').value,n=0;document.querySelectorAll('#cases tbody tr').forEach(r=>{{let yes=r.dataset.phase===phase&&r.dataset.configuration===config.value&&r.textContent.toLowerCase().includes(q)&&(mode==='all'||r.dataset.changed==='true');r.hidden=!yes;if(yes)n++}});document.getElementById('count').textContent=n+' requests shown'}}['phase','configuration','mode','search'].forEach(id=>document.getElementById(id).addEventListener('input',update));update();</script></html>'''
    assert len(summary)==14 and len(cases)==1692
    assert all(len([r for r in cases if r['phase']==p and r['configuration']==c])==188 for p,c in {(r['phase'],r['configuration']) for r in cases})
    assert not __import__('re').search(r'\b\d{9}\b',text)
    (OUT/'CAP-SIS-training-study.html').write_text(text,encoding='utf-8')
    shutil.copyfile(STUDY/'study_summary.json',OUT/'CAP-SIS-training-study.json')
    notes='''CAP-SIS model-training study

Capacity counting remains corrected. This study did not overwrite an approved
model, change input names or labels, change staff-review rules, register students,
or commit generated results.

Phase 1: nested student-grouped training-only selection over 144 parameter
combinations per schema/version. Better mixed-fold scores did not reliably
transfer to Fall. The updated34 procedure failed its outer erroneous-rejection
guardrail; it was not promoted.

Phase 2: same search grid, selected using earlier-to-later training-term
development predictions with overlapping students purged. It also did not
establish a clear replacement. These parameter-selection scores are not
independent performance estimates.

One original34 candidate improves course suggestions (146 -> 155) and room
balance (20.70 -> 20.27 percentage-point gap), but reduces verifiable preferred
sections (107 -> 93) and Fall category agreement (56.9% -> 50.0%).

The constant-category research comparator yields 163 suggestions and 120
preferred sections, compared with the current updated34 tree's 150 and 111.
The physical-room gaps are 20.56 and 20.70 points respectively. It bypasses
learned category routing; it is not an approved tree replacement, an eligibility
certificate, or permission to bypass staff review in a real system.

All stages use identical 188 Fall requests and corrected capacity background.
All main and expansion plans passed recorded remaining-room checks. Archive
timing and historical feature reconstruction remain unverified. Fall was already
inspected; all experiments, including unsuccessful ones, are retained.

Conclusion: do not claim model tuning solved the overall weakness. Retain the
approved baseline and investigate the learned category's routing role and missing
departmental evidence. A future advisory experiment must preserve review for
rejection/new-section cases and all room/capacity rules.

Software verification: 78 focused tests passed, including fold isolation,
encoder isolation, chronological boundaries, metric agreement and rejection
guardrails. Source models and corrected baseline outputs were preserved.
'''
    (OUT/'CAP-SIS-training-study-notes.txt').write_text(notes,encoding='utf-8')
    modified=subprocess.check_output(['git','diff','--name-only'],cwd=ROOT,text=True).splitlines()
    added=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=ROOT,text=True).splitlines()
    files=sorted(set(modified+added));patch=[]
    assert all(p=='.gitignore' or p.startswith('last-and-final-system/') for p in files)
    assert all(Path(p).suffix in ('.py','.md','.txt') or p=='.gitignore' for p in files)
    for name in files:
        old=subprocess.run(['git','show','HEAD:'+name],cwd=ROOT,capture_output=True).stdout.decode('utf-8') if name in modified else ''
        new=(ROOT/name).read_text(encoding='utf-8')
        patch.append(f'diff --git a/{name} b/{name}\n')
        patch.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+name if name in modified else '/dev/null',tofile='b/'+name))
    (OUT/'CAP-SIS-code-changes.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
    with zipfile.ZipFile(OUT/'CAP-SIS-code-changes.zip','w',zipfile.ZIP_DEFLATED) as z:
        for name in files:z.write(ROOT/name,name)
        z.writestr('CHANGESET.txt','Base: last-and-final at 038644bada5de3a0e65b43ef8bfd38d9f7decb4e\nCapacity population correction plus documented model-training experiments. No generated student-level results.\nRead BRANCH_EXECUTION.md and MODEL_TUNING.md. No approved model or inference default was replaced.\n')
    print(json.dumps({'case_rows':len(cases),'plans_including_department':len(summary),'code_files':len(files),'approved_models_replaced':False},indent=2))


if __name__=='__main__':render()

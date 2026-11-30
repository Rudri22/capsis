"""Create a private, self-contained department comparison and discrepancy review."""
from pathlib import Path
import html
import json
import shutil

BASE=Path(__file__).resolve().parent.parent
SOURCE=BASE/'work/capsis/local-output/department-study-verified'
OUT=BASE/'outputs'
NAMES={'department':'Department','original-34':'Original 34','original-11':'Original 11','updated-34':'Updated 34','updated-11':'Updated 11'}
esc=lambda x:html.escape(str(x))
fmt=lambda x:'Unknown' if x is None else f'{x*100:.1f} pp'


def charts(data,superseded=False):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'svg.fonttype':'none'})
    keys=list(NAMES);summary=data['summary'];x=np.arange(len(keys))
    fig,axes=plt.subplots(1,2,figsize=(13.8,5.0),layout='constrained')
    fig.set_facecolor('#f6f9f9')
    a=axes[0]
    bars=a.bar(x-.18,[summary[k]['course_placements_or_specific_proposals'] for k in keys],width=.36,color='#146e75',label='Course placements / specific proposals')
    bars2=a.bar(x+.18,[summary[k]['verifiable_requested_section_matches'] for k in keys],width=.36,color='#d99529',label='Verifiable requested sections')
    a.bar_label(bars,padding=3,fontsize=10);a.bar_label(bars2,padding=3,fontsize=10)
    a.set_ylim(0,215);a.set_ylabel('Requests');a.set_title('Student requests: department and systems',loc='left',weight='bold')
    a.legend(frameon=False,loc='upper right',fontsize=9)
    a.set_xticks(x,[NAMES[k].replace(' ','\n') for k in keys]);a.grid(axis='y',alpha=.15);a.set_axisbelow(True)
    b=axes[1]
    vals=[summary[k]['physical_room_bottleneck_balance_gap']*100 for k in keys]
    bars=b.bar(x,vals,color=['#566b72','#a4c6c8','#a4c6c8','#146e75','#d99529'])
    b.bar_label(bars,labels=[f'{v:.1f}' for v in vals],padding=4)
    b.set_ylim(0,30);b.set_ylabel('Average occupancy gap (percentage points)')
    b.set_title('Physical-room balance: lower is more even',loc='left',weight='bold')
    b.set_xticks(x,[NAMES[k].replace(' ','\n') for k in keys]);b.grid(axis='y',alpha=.15);b.set_axisbelow(True)
    for ax in axes:
        ax.spines[['top','right']].set_visible(False)
    fig.suptitle('Historical allocation results — SUPERSEDED' if superseded else 'CAP-SIS versus recorded department decisions',fontsize=18,weight='bold',x=.01,ha='left')
    foot='Same 188 requests; 180 verifiable section preferences. Room projections use a fixed noncohort population and 23 comparable courses.'
    if superseded:foot+='\nDiagnostic of the earlier capacity-population bug. Current replay: CAP-SIS-capacity-corrected.html.'
    fig.supxlabel(foot,fontsize=9)
    fig.savefig(OUT/'CAP-SIS-department-comparison.png',dpi=180)
    fig.savefig(OUT/'CAP-SIS-department-comparison.svg')
    plt.close(fig)


def render():
    data=json.loads((SOURCE/'department_comparison.json').read_text())
    details=json.loads((SOURCE/'request_review.json').read_text())
    sections=json.loads((SOURCE/'section_loads.json').read_text())
    OUT.mkdir(exist_ok=True)
    charts(data)
    svg=(OUT/'CAP-SIS-department-comparison.svg').read_text(encoding='utf-8')
    svg=svg[svg.index('<svg'):]
    keys=list(NAMES)
    headings='<tr><th>Measure</th>'+''.join(f'<th>{esc(NAMES[k])}</th>' for k in keys)+'</tr>'
    measures=[('Course placements / specific section proposals','course_placements_or_specific_proposals','int'),
        ('Students receiving at least one of their selected requests','students_receiving_at_least_one','int'),
        ('Students with every selected request placed / proposed','students_with_all_selected_requests_placed','int'),
        ('Verifiable requested sections matched (180 known preferences)','verifiable_requested_section_matches','int'),
        ('Staff-review requests pending','review_pending','int'),
        ('Average physical-room occupancy gap (23 courses; lower is more even)','physical_room_bottleneck_balance_gap','gap'),
        ('Average published-limit occupancy gap (21 courses; lower is more even)','published_section_balance_gap','gap'),
        ('Physical-room time-weighted use on the compared timetable','physical_room_time_weighted_utilization','pct')]
    metric_rows=''
    for label,field,kind in measures:
        values=[]
        for key in keys:
            v=data['summary'][key][field]
            values.append('—' if v is None else fmt(v) if kind=='gap' else f'{v:.1%}' if kind=='pct' else str(v))
        metric_rows+='<tr><th>'+esc(label)+'</th>'+''.join('<td>'+esc(v)+'</td>' for v in values)+'</tr>'
    gap_rows=''
    for row in data['updated34_disagreement_breakdown']:
        gap_rows+='<tr>'+''.join('<td>'+esc(row[k])+'</td>' for k in ('department','tree','requests','system_section_proposals','potential_requested_section_gains','requested_section_losses_or_pending'))+'</tr>'
    case_rows=''
    for row in details:
        course_gap=f'Room balance for the whole course: department {fmt(row["course_physical_gap_department"])}; system {fmt(row["course_physical_gap_system"])}.'
        choices=row['known_preference']['choices']
        pref=' or '.join(choices) if choices else 'Unknown / invalid section answer'
        case_rows+=f'<tr data-model="{row["configuration"]}" data-gap="{str(row["category_disagreement"]).lower()}" data-gain="{str("Potential requested-section gain" in row["flags"]).lower()}" data-loss="{str("Requested-section loss or pending" in row["flags"]).lower()}"><th>{esc(row["request_id"])}<br>{esc(row["course"])}<br><small>{esc(row["student"])}</small></th><td>{esc(row["department_category"])}<br>CRN {esc(row["department_crn"] or "—")}</td><td>{esc(row["tree_prediction"])}<br>Final proposed CRN {esc(row["system_crn"] or "—")}<br>{esc(row["staff_review"])}</td><td>{esc(pref)}<br>Department matched: {"yes" if row["department_matches_preference"] else "no"}<br>System matched: {"yes" if row["system_matches_preference"] else "no"}</td><td>{esc("; ".join(row["flags"]))}<br><small>{esc(course_gap)} This is a batch-level comparison; it does not identify this request as the cause.</small></td></tr>'
    course_rows=''
    for row in data['course_comparison']:
        course_rows+=f'<tr><th>{esc(row["course"])}<br><small>{row["sections"]} sections</small></th>'
        for key in keys:
            v=row['plans'][key]
            course_rows+=f'<td>{v["course_proposals"]} course requests<br>{v["requested_matches"]} requested sections<br>Physical gap: {fmt(v["physical_gap"])}<br>Published gap: {fmt(v["published_gap"])}</td>'
        course_rows+='</tr>'
    sec_rows=''
    for row in sections:
        sec_rows+=f'<tr><th>{esc(row["course"])} / {esc(row["crn"])}</th><td>{esc(row["published_capacity"])}</td>'+''.join(f'<td>{row[k]:g}</td>' for k in keys)+'</tr>'
    room_rows=''
    def time(m):return f'{m//60:02d}:{m%60:02d}'
    for row in data['physical_room_intervals']:
        room_rows+=f'<tr><th>{esc(row["room"])}<br>{esc(row["day"])} {time(row["start"])}–{time(row["end"])}</th><td>{esc(" / ".join(row["crns"]))}</td><td>{row["capacity"]:g}</td>'
        for key in keys:
            v=row['loads'][key];cl=' class="flag"' if v>row['capacity'] else ''
            room_rows+=f'<td{cl}>{v:g} ({v/row["capacity"]:.0%})</td>'
        room_rows+='</tr>'
    sensitivity=''
    for key in keys:
        v=data['summary'][key]
        sensitivity+=f'<tr><th>{esc(NAMES[key])}</th><td>{fmt(v["physical_room_bottleneck_balance_gap"])}</td><td>{fmt(v["net_release_sensitivity_physical_gap"])}</td><td>{fmt(v["excluding_any_overcapacity_course_physical_gap"])}</td></tr>'
    issue=data['capacity_reconstruction_issue']
    text=f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS versus department</title>
    <style>body{{font:16px system-ui,sans-serif;color:#20393e;background:#f6f9f9;max-width:1500px;margin:35px auto;padding:0 24px}}h1,h2{{color:#0b6167}}table{{border-collapse:collapse;width:100%;background:white;margin:18px 0}}th,td{{padding:12px;border:1px solid #d5dfe1;text-align:left;vertical-align:top}}thead{{background:#e2efef}}small{{color:#52666d}}.notice{{background:#fff0cf;padding:18px;border-left:5px solid #bb7b14}}.scroll{{overflow:auto}}svg{{max-width:100%;height:auto}}input,select{{font:inherit;padding:9px;margin:6px}}summary{{cursor:pointer;font-weight:600;margin:20px 0}}.flag{{background:#fce4dc;font-weight:600}}code{{overflow-wrap:anywhere}}@media print{{input,select{{display:none}}body{{margin:0}}}}</style>
    <h1>Does CAP-SIS improve on the department?</h1><p>Same 188 Fall requests from 145 students; 32 requested courses. Focus: requested-course fulfillment, requested-section fulfillment and physical-room balance. This is a new comparison of the previously saved outputs, not a new training run.</p>
    <p class="notice"><b>The current frozen runs do not establish the department's two-part win.</b> Updated 34 has 125 verifiable requested-section matches versus the department's 124, but suggests placements for 161 course requests versus 181 recorded department placements. Its estimated physical-room balance is less even on the paired population. Updated 11 suggests more placements than Updated 34, but fulfills fewer recorded section preferences. Staff-review cases remain pending, not rejected.</p>
    {svg}
    <h2>Student outcomes and room balance</h2><p>Department values are recorded outcomes. System values are advisory proposals. Requested-section counts use 180 verifiable preferences; eight missing or wrong-course section answers remain unknown. The earlier 128 department “requested section” category labels include broader classification rules and are not the same measure as these strict CRN matches.</p>
    <div class="scroll"><table><thead>{headings}</thead><tbody>{metric_rows}</tbody></table></div>
    <p><b>Balance means occupancy relative to capacity.</b> For example, 80% versus 60% room use is a 20 percentage-point gap. We calculate each section's highest required physical-room utilization, then its course's largest-to-smallest section gap. The table averages these gaps over the same 23 courses. A smaller gap is more even. Published section limits are measured separately over 21 courses with positive known limits in every section.</p>
    <h2>What is inside the updated 34-input model's 41% disagreement?</h2><p>There are 77 category disagreements out of 188 requests (41.0%). The allocator can change the practical outcome, so a different tree category is not automatically a worse allocation.</p>
    <div class="scroll"><table><thead><tr><th>Department category</th><th>Tree prediction</th><th>Requests</th><th>Final specific proposals</th><th>Potential requested-section gains</th><th>Requested-section losses / pending</th></tr></thead><tbody>{gap_rows}</tbody></table></div>
    <p>Across all 188 requests, Updated 34 gives 27 requests a verifiable preferred section that the department did not give them, but 26 department-preferred placements are not reproduced or remain pending. Net: one additional preferred-section match. It suggests a section for five department-rejected requests, while 25 department-placed requests remain pending. These potential gains require review of the underlying eligibility, clash and capacity evidence.</p>
    <h2>A capacity issue changes the interpretation</h2><p class="notice">The earlier replay estimated starting enrollment by subtracting <em>all</em> used override holders, but added back only proposals for this selected cohort. That removes some noncohort seats from the modeled room loads. The room figures previously reported therefore did not establish an improvement over the department on a matched population.</p>
    <p>Example: EECE 435L, CRN 11421, room SRB 413 has recorded physical capacity 50. The archive has {issue['archived_enrollment']:g} students. The old starting estimate was {issue['old_start_estimate']:g}. There are {issue['recorded_cohort_placements']} recorded cohort placements in that section, so holding other students fixed leaves {issue['paired_background']:g}. Updated 34 suggests {issue['system_cohort_proposals']} cohort placements: {issue['paired_load_no_release']:g} total, or {issue['paired_load_with_explicit_releases']:g} if its explicitly proposed outgoing switches are completed. Both exceed the recorded room figure of 50. Archive timing is unverified, so this is a capacity-consistency problem to resolve, not proof of an actual unsafe class.</p>
    <p>Several recorded department room loads also exceed room figures. We show these as source-data flags rather than assuming split lab groups, silently changing capacities or treating the department's records as complete request-time snapshots.</p>
    <details><summary>Room-balance sensitivity checks</summary><p>The first two columns use the same 23 courses. The third excludes any course touching a room above its recorded capacity in any plan, leaving the same 19 courses for every plan. The department remains more even under both checks.</p><table><thead><tr><th>Plan</th><th>Main paired physical gap</th><th>After explicit system switch releases</th><th>Excluding above-capacity courses</th></tr></thead><tbody>{sensitivity}</tbody></table></details>
    <h2>Inspect the individual disagreements</h2><p>Select a configuration and review the final section proposal beside the department outcome. “Potential gain” means better stated preference fulfillment; it does not certify that missing department rules or all capacities have been verified.</p>
    <select id="model" aria-label="Configuration"><option value="updated-34">Updated 34</option><option value="updated-11">Updated 11</option><option value="original-34">Original 34</option><option value="original-11">Original 11</option></select><select id="filter" aria-label="Case filter"><option value="gap">Tree-category disagreements</option><option value="all">All requests</option><option value="gain">Potential requested-section gains</option><option value="loss">Requested-section losses or pending</option></select><input id="search" aria-label="Search cases" placeholder="Request ID, course or CRN"><span id="count"></span>
    <div class="scroll"><table id="cases"><thead><tr><th>Request</th><th>Department</th><th>Tree → final system proposal</th><th>Verifiable section preference</th><th>Interpretation</th></tr></thead><tbody>{case_rows}</tbody></table></div>
    <h2>Course-by-course comparison</h2><p>Every cell shows course placements/proposals, strict requested-section matches, physical-room balance gap and published-section balance gap. A lower gap can accompany fewer course placements or fewer preferred sections; inspect both.</p><div class="scroll"><table><thead><tr><th>Course</th>{''.join('<th>'+esc(NAMES[k])+'</th>' for k in keys)}</tr></thead><tbody>{course_rows}</tbody></table></div>
    <details><summary>All 88 section loads on the paired population</summary><p>System load = archived department enrollment − recorded cohort placements + system cohort proposals. Noncohort students are held fixed. Switch-release sensitivity is in the underlying local analysis; the table shows the conservative no-release comparison.</p><div class="scroll"><table><thead><tr><th>Course / CRN</th><th>Published limit</th>{''.join('<th>'+esc(NAMES[k])+'</th>' for k in keys)}</tr></thead><tbody>{sec_rows}</tbody></table></div></details>
    <details><summary>Physical room, day and time comparison: 163 intervals in 33 rooms</summary><p>Simultaneous and partly overlapping meetings are combined. Each active section is counted once per interval, including other courses sharing the room. Red cells exceed the recorded physical capacity; these need reconciliation. Each section is assumed to require all its listed meetings, with no invented lab-group split.</p><div class="scroll"><table><thead><tr><th>Room / day / time</th><th>Active CRNs</th><th>Physical capacity</th>{''.join('<th>'+esc(NAMES[k])+'</th>' for k in keys)}</tr></thead><tbody>{room_rows}</tbody></table></div></details>
    <details><summary>Method, evidence and limitations</summary><ul>{''.join('<li>'+esc(n)+'</li>' for n in data['notes'])}</ul><p>Recorded label sources: {esc(data['label_evidence_sources'])}. This private report includes pseudonymous request-level details. No generated student-level results have been committed.</p></details>
    <script>function update(){{let model=document.getElementById('model').value,mode=document.getElementById('filter').value,q=document.getElementById('search').value.toLowerCase(),n=0;document.querySelectorAll('#cases tbody tr').forEach(r=>{{let yes=r.dataset.model===model&&r.textContent.toLowerCase().includes(q)&&(mode==='all'||r.dataset[mode]==='true');r.hidden=!yes;if(yes)n++}});document.getElementById('count').textContent=n+' requests shown'}}['model','filter','search'].forEach(id=>document.getElementById(id).addEventListener('input',update));update();</script></html>'''
    assert len([r for r in details if r['configuration']=='updated-34' and r['category_disagreement']])==77
    assert len(details)==752 and len(sections)==88 and len(data['physical_room_intervals'])==163
    assert sum(r['requests'] for r in data['updated34_disagreement_breakdown'])==77
    assert not __import__('re').search(r'\b\d{9}\b',text), 'Review possible raw identifier'
    (OUT/'CAP-SIS-versus-department.html').write_text(text,encoding='utf-8')
    shutil.copyfile(SOURCE/'department_comparison.json',OUT/'CAP-SIS-department-comparison.json')
    print(json.dumps({'report':'CAP-SIS-versus-department.html','review_rows':len(details),
        'default_mismatches':77,'section_rows':len(sections),'room_interval_rows':len(data['physical_room_intervals'])},indent=2))


if __name__=='__main__':render()

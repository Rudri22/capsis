"""Compare fixed-depth-five full-system plans with the preserved baselines."""

import _paths  # Resolve the independent system without moving its files.
import argparse
from collections import defaultdict
import html
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from category_evaluation import REQUEST_TIME_CONFIRMATION, category_metrics
from prepare_fall_tree_inputs import digest
from replay_capacity import CAPACITY_BASIS
from train_from_organized import ROOT


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def preferences(requests, sections, corrections):
    """Use explicit same-course CRNs, all-sections requests and user corrections."""
    result = {}
    for rid, row in requests.iterrows():
        offered = set(sections[sections.course.isin({row.course, row.cross_listed_as})].index)
        text = row.requested_crn_raw.strip()
        if rid in corrections:
            choices = {row.requested_crn} & offered
        elif re.fullmatch(r'all\s+sec(?:tions?)?\.?', text, flags=re.I):
            choices = offered
        else:
            choices = (set(re.findall(r'(?<!\d)\d{5}(?!\d)', text)) |
                       ({row.requested_crn} if row.requested_crn else set())) & offered
        result[rid] = choices
    return result


def placement_counts(table):
    used = table[table.proposed_crn.ne('')][['student', 'proposed_crn']].drop_duplicates()
    return used.proposed_crn.value_counts()


def balance(table, sections, snapshot, rooms, courses):
    """Common course scope; all overlapping room users remain in the population."""
    counts = placement_counts(table)
    background = pd.to_numeric(snapshot.protected_background, errors='coerce')
    loads = background + counts.reindex(background.index, fill_value=0)
    room_rates, memberships = {}, defaultdict(list)
    for key, room in rooms.items():
        members = room['members']
        if not set(members) <= set(loads.index) or loads.reindex(members).isna().any():
            raise ValueError('Room population has missing background occupancy')
        room_rates[key] = float(loads.reindex(members).sum() / room['physical_capacity'])
        for crn in members:
            memberships[crn].append(key)
    per_course = {}
    for course in sorted(courses):
        group = sections[sections.course.eq(course)]
        if len(group) < 2:
            continue
        physical_gap = published_gap = None
        excluded = [c for c in group.index if c not in snapshot.index or not memberships[c]
                    or snapshot.loc[c, 'status'] != 'usable_conditional_reconstruction']
        if not excluded:
            rates = [max(room_rates[k] for k in memberships[c]) for c in group.index]
            physical_gap = float(max(rates) - min(rates))
        limits = pd.to_numeric(group.published_capacity_used, errors='coerce')
        if limits.gt(0).all() and loads.reindex(group.index).notna().all() and loads.reindex(group.index).ge(0).all():
            rates = loads.reindex(group.index) / limits
            published_gap = float(rates.max() - rates.min())
        per_course[course] = dict(sections=len(group), physical_room_gap=physical_gap,
                                  published_section_gap=published_gap,
                                  physical_exclusion='Unresolved section/room evidence: '+', '.join(excluded) if excluded else '')
    physical = [v['physical_room_gap'] for v in per_course.values() if v['physical_room_gap'] is not None]
    published = [v['published_section_gap'] for v in per_course.values() if v['published_section_gap'] is not None]
    return dict(physical_room_gap=float(np.mean(physical)) if physical else None,
        physical_balance_courses=len(physical),
        published_section_gap=float(np.mean(published)) if published else None,
        published_balance_courses=len(published), per_course=per_course)


def score_plan(table, choices, sections, snapshot, rooms, *, department=False):
    placed = table.proposed_crn.ne('')
    preferred = pd.Series({rid: row.proposed_crn in choices[rid] for rid, row in table.iterrows()})
    result = dict(requests=len(table), course_suggestions=int(placed.sum()),
        students_with_any_suggestion=int(placed.groupby(table.student).any().sum()),
        students_with_all_selected_requests_suggested=int(placed.groupby(table.student).all().sum()),
        requested_section_suggestions=int(preferred.sum()), known_preferences=sum(bool(c) for c in choices.values()),
        unknown_preference_suggestions=int(sum(placed.loc[rid] and not c for rid, c in choices.items())),
        staff_reviews=None if department else int(table.staff_review.ne('').sum()),
        new_section_predictions=None if department else int(table.tree_prediction.eq('new section').sum()),
        balance=balance(table, sections, snapshot, rooms, set(table.course)))
    if not department:
        result['category_metrics'] = category_metrics(table.recorded_tree_label, table.tree_prediction)
    return result


def transitions(before, after, choices):
    if not before.index.equals(after.index):
        raise ValueError('Plan transitions require the same ordered requests')
    a, b = before.proposed_crn.ne(''), after.proposed_crn.ne('')
    pa = pd.Series({rid: row.proposed_crn in choices[rid] for rid, row in before.iterrows()})
    pb = pd.Series({rid: row.proposed_crn in choices[rid] for rid, row in after.iterrows()})
    return dict(course_suggestion_gains=int((~a & b).sum()), course_suggestion_losses=int((a & ~b).sum()),
        requested_section_gains=int((~pa & pb).sum()), requested_section_losses=int((pa & ~pb).sum()),
        reassigned_with_suggestions_in_both=int((a & b & before.proposed_crn.ne(after.proposed_crn)).sum()),
        category_changes=int(before.tree_prediction.ne(after.tree_prediction).sum()),
        new_section_to_other=int((before.tree_prediction.eq('new section') & after.tree_prediction.ne('new section')).sum()),
        other_to_new_section=int((before.tree_prediction.ne('new section') & after.tree_prediction.eq('new section')).sum()))


def evaluate(study, run, baseline, output):
    study, run, baseline, output = (Path(p).resolve() for p in (study, run, baseline, output))
    output.mkdir(parents=True, exist_ok=False)
    protocol = json.loads((study/'protocol.json').read_text())
    for name, expected in protocol['baseline_files'].items():
        if digest(ROOT/name) != expected:
            raise ValueError('A preserved baseline model or replay changed')
    tables, reports, hashes = {}, {}, {}
    reference = reconciliation = None
    for phase, base in [('baseline', baseline), ('depth-five', study)]:
        for version in ('original', 'updated'):
            folder = base/version/('results' if phase == 'depth-five' else '')
            report_path = folder/'fall_final_system_replay.json'
            report = json.loads(report_path.read_text())
            if report.get('capacity_basis') != CAPACITY_BASIS:
                raise ValueError('Superseded capacity accounting cannot enter the comparison')
            current = report['capacity_reconciliation']
            for name, field in [('capacity_snapshot.csv', 'snapshot_sha256'), ('room_resource_inventory.json', 'room_inventory_sha256')]:
                if digest(folder/name) != current[field]:
                    raise ValueError('Saved resource evidence changed')
            if reconciliation is None:
                reconciliation = current
            elif current != reconciliation:
                raise ValueError('Plans do not share the same source facts and resource population')
            for n in ('34', '11'):
                key = f'{phase}/{version}-{n}'
                path = folder/f'fall_{n}_system_results.csv'
                table = read(path).set_index('request_id')
                facts = table[['student', 'course', 'requested_crn', 'recorded_tree_label', 'recorded_placed_crn', 'recorded_outcome']]
                if reference is None:
                    reference = facts
                elif not reference.equals(facts):
                    raise ValueError('Ordered requests or evaluation source facts differ')
                if len(table) != 188 or not table.index.is_unique or table.student.nunique() != 145:
                    raise ValueError('Approved Fall cohort differs')
                audit = json.loads((folder/f'capacity_audit_{n}.json').read_text())
                for scenario in ('main', 'historical_expansion_scenario'):
                    if not audit[scenario]['checked'] or audit[scenario]['additional_room_capacity_violations'] != 0:
                        raise ValueError('A plan failed recorded room constraints')
                reports[key], tables[key] = report, table
                hashes[str(path.relative_to(ROOT))] = digest(path)
    # Unchanged 11-input fits must reproduce the saved plans as well as categories.
    for version in ('original', 'updated'):
        fields = ['tree_prediction', 'proposed_crn', 'staff_review', 'historical_expansion_scenario_crn']
        if not tables[f'baseline/{version}-11'][fields].equals(tables[f'depth-five/{version}-11'][fields]):
            raise ValueError('An unchanged 11-input control did not reproduce its plan; investigate before attribution')
    sections = read(ROOT/'last_final_data/allocator data.csv')
    sections = sections[sections.term_code.eq('202710')].set_index('crn')
    requests = read(run/'sources/clean/requests.csv').set_index('request_id').loc[reference.index]
    choices = preferences(requests, sections, set(read(ROOT/'last_final_data/other data/request corrections.csv').request_id))
    snapshot = read(baseline/'updated/capacity_snapshot.csv').set_index('crn')
    rooms = json.loads((baseline/'updated/room_resource_inventory.json').read_text())
    first = tables['baseline/updated-34']
    department = first.copy()
    department['proposed_crn'] = department.recorded_placed_crn.where(department.recorded_outcome.str.startswith('placed'), '')
    summaries = {'department': score_plan(department, choices, sections, snapshot, rooms, department=True)}
    for key, table in tables.items():
        summaries[key] = score_plan(table, choices, sections, snapshot, rooms)
        summaries[key]['room_checks'] = dict(main=True, historical_expansion_scenario=True, resources=len(rooms), additional_violations=0)
    changes, cases = {}, []
    for version in ('original', 'updated'):
        for n in ('34', '11'):
            configuration = f'{version}-{n}'
            before, after = tables[f'baseline/{configuration}'], tables[f'depth-five/{configuration}']
            changes[configuration] = transitions(before, after, choices)
            a, b = summaries[f'baseline/{configuration}'], summaries[f'depth-five/{configuration}']
            changes[configuration]['numerical_checks'] = dict(
                course_suggestions_not_lower=b['course_suggestions'] >= a['course_suggestions'],
                requested_sections_not_lower=b['requested_section_suggestions'] >= a['requested_section_suggestions'],
                fully_served_students_not_lower=b['students_with_all_selected_requests_suggested'] >= a['students_with_all_selected_requests_suggested'],
                room_gap_lower=b['balance']['physical_room_gap'] < a['balance']['physical_room_gap'] - 1e-12)
            for rid, row in after.iterrows():
                old = before.loc[rid]
                fields = ('tree_prediction', 'proposed_crn', 'staff_review')
                if all(row[k] == old[k] for k in fields):
                    continue
                cases.append(dict(configuration=configuration, request_id=rid, course=row.course,
                    recorded_category=row.recorded_tree_label, recorded_crn=row.recorded_placed_crn,
                    old_category=old.tree_prediction, new_category=row.tree_prediction,
                    old_suggestion=old.proposed_crn, new_suggestion=row.proposed_crn,
                    old_preferred=old.proposed_crn in choices[rid], new_preferred=row.proposed_crn in choices[rid],
                    old_review=old.staff_review, new_review=row.staff_review,
                    reviewer_assessment='', reviewer_reason=''))
    report = dict(protocol=protocol, request_time_confirmation=REQUEST_TIME_CONFIRMATION,
        capacity_basis=CAPACITY_BASIS, capacity_reconciliation=reconciliation,
        summary=summaries, changes=changes, source_sha256=hashes,
        controls='Both original and updated 11-input depth-five controls reproduced all saved categories, main/scenario CRNs and review explanations.',
        notes=[
            'The changed 34-input models differ only in maximum depth: four to five. Parameters are fixed before these allocator runs; no replacement is selected.',
            'All eight model plans use the same 188 requests / 145 students, same capacity snapshot and identical recorded room constraints. All main and expansion plans passed those room checks.',
            'Explicit preferences are known for 180 of 188 requests; no preferred section is guessed for the other eight.',
            'Room balance is the mean within-course gap in section bottleneck physical-room occupancy rates, evaluated on a common complete multi-section course inventory. Every overlapping room user is counted. Published-section balance is reported separately.',
            'This physical-room mean uses 21 fully usable courses, excluding EECE 380 and EECE 435L because their additional archived sections 13462 and 13506 retain flagged negative original estimates. Their request outcomes remain included in all request/student counts. Earlier 23-course room diagnostics are a different scope and their absolute gaps must not be compared directly with this mean.',
            'Lower occupancy gaps are more even, but they can also result from serving fewer requests. Placement and preference losses must be reported beside them.',
            'Model outputs are suggestions and staff reviews. New-section predictions are not sections opened; actual new-section need still requires staff assessment.',
            'Background enrollment is protected. Proposed switch releases are not spent before confirmation. Department archival excesses and unresolved source contradictions are not repaired by this experiment.',
            'Staff-confirmed request-time availability is accepted. Fall was already inspected; this is a retrospective development comparison, not proof of future performance.',
            'No fitted baseline, inference default, student registration or staff-review rule was changed.'])
    (output/'depth_comparison.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    pd.DataFrame(cases).to_csv(output/'changed_cases.csv', index=False)
    course_rows = []
    for key, entry in summaries.items():
        for course, measures in entry['balance']['per_course'].items():
            course_rows.append(dict(configuration=key, course=course, **measures))
    pd.DataFrame(course_rows).to_csv(output/'course_balance.csv', index=False)
    render(report, cases, output/'CAP-SIS-depth-comparison.html')
    print(json.dumps({k: {field: value for field, value in v.items() if field not in ('balance', 'category_metrics')} | {'room_gap_pp': v['balance']['physical_room_gap'] * 100} for k, v in summaries.items()}, indent=2))
    return report


def render(report, cases, destination):
    esc = lambda v: html.escape(str(v))
    def table(headings, rows):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(c)+'</th>' for c in headings)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'
    rows, transitions_rows = [], []
    for key, v in report['summary'].items():
        category = v.get('category_metrics')
        rows.append([key, v['course_suggestions'], v['requested_section_suggestions'],
            v['students_with_all_selected_requests_suggested'],
            f'{v["balance"]["physical_room_gap"] * 100:.2f}', f'{v["balance"]["published_section_gap"] * 100:.2f}',
            v['staff_reviews'] if v['staff_reviews'] is not None else '—',
            v['new_section_predictions'] if v['new_section_predictions'] is not None else '7 recorded new-section placements',
            f'{category["accuracy"]:.1%}' if category else '—'])
    for key, v in report['changes'].items():
        transitions_rows.append([key, v['course_suggestion_gains'], v['course_suggestion_losses'],
            v['requested_section_gains'], v['requested_section_losses'], v['reassigned_with_suggestions_in_both'],
            v['new_section_to_other'], v['other_to_new_section']])
    interpretations = []
    for version in ('original', 'updated'):
        a, b = (report['summary'][f'{phase}/{version}-34'] for phase in ('baseline', 'depth-five'))
        interpretations.append(f'<p><b>{version.capitalize()} 34 inputs:</b> course suggestions {a["course_suggestions"]} → {b["course_suggestions"]}; requested-section suggestions {a["requested_section_suggestions"]} → {b["requested_section_suggestions"]}; room gap {a["balance"]["physical_room_gap"] * 100:.2f} → {b["balance"]["physical_room_gap"] * 100:.2f} percentage points; new-section predictions {a["new_section_predictions"]} → {b["new_section_predictions"]}. Review these measures together; a smaller gap alone does not establish an overall improvement.</p>')
    case_rows = [[c[k] for k in ('configuration', 'request_id', 'course', 'recorded_category', 'old_category', 'new_category', 'old_suggestion', 'new_suggestion', 'old_preferred', 'new_preferred', 'old_review', 'new_review')] for c in cases]
    physical_courses = report['summary']['baseline/updated-34']['balance']['physical_balance_courses']
    published_courses = report['summary']['baseline/updated-34']['balance']['published_balance_courses']
    text = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS depth comparison</title><style>body{{font:16px system-ui,sans-serif;line-height:1.5;background:#f6f9f9;color:#20383e;max-width:1500px;margin:32px auto;padding:0 24px}}h1,h2{{color:#0b6067}}table{{border-collapse:collapse;width:100%;background:white;margin:18px 0}}th,td{{padding:10px;border:1px solid #ccdadd;text-align:left;vertical-align:top}}thead{{background:#e2efef}}.scroll{{overflow:auto}}.note{{padding:16px;background:#fff1d4}}details{{background:white;padding:12px;margin:16px 0}}summary{{cursor:pointer;font-weight:bold}}</style>
<h1>Does a deeper tree improve the full system?</h1><p>Prepared 30 November 2026. Fixed depth five compared with preserved baselines on the same 188 requests / 145 students. {esc(REQUEST_TIME_CONFIRMATION)}</p>
<p class="note">All fitted baselines and inference defaults remain unchanged. These are retrospective suggestions for staff assessment, not executed registrations or approved new sections. This report contains private request-level details.</p>
<h2>What happened</h2>{''.join(interpretations)}<p>{esc(report['controls'])}</p>
<h2>Full-system results</h2><p>“Baseline” uses depth four for 34 inputs and depth five for 11 inputs. Every “depth-five” model uses depth five; leaf size, class weighting, threshold and all allocator rules are fixed. Department figures are recorded placements; model figures are suggestions. Preferences are verifiable for 180 requests; student-completion counts refer to all selected requests for each of 145 students.</p>
{table(['Plan','Course suggestions / dept. placements','Requested-section suggestions / dept. matches','Students with every selected request suggested / placed','Physical-room gap (pp)','Published-limit gap (pp)','Staff reviews','New-section predictions / dept. placements','Category agreement'],rows)}
<p>Physical-room balance compares the same {physical_courses} complete multi-section courses. Each section's occupancy rate is the highest rate among all its required room/time intervals, counting all overlapping sections; each course's gap is its highest minus lowest section rate. The table averages these gaps equally across courses. Published-limit balance uses {published_courses} courses with positive published limits in every section. Lower gaps mean more even occupancy; course-level details are in the accompanying CSV.</p>
<h2>Who gained and who lost?</h2><p>Net totals can hide offsetting gains and losses. A request can gain a requested section by moving from another suggested section, without being a new course suggestion.</p>
{table(['Configuration','Gain course suggestion','Lose course suggestion','Gain requested section','Lose requested section','Changed section with suggestion in both','New-section → other category','Other category → new-section'],transitions_rows)}
<h2>Capacity and interpretation checks</h2><ul>{''.join('<li>'+esc(v)+'</li>' for v in report['notes'])}</ul>
<details><summary>Changed requests for staff review</summary><p>All category, section or review-explanation changes are shown. The separate CSV includes blank assessment/reason fields.</p>{table(['Configuration','Request','Course','Recorded category','Old category','New category','Old suggested CRN','New suggested CRN','Old requested-section match','New requested-section match','Old review','New review'],case_rows)}</details>
<details><summary>Protocol declared before candidate allocator runs</summary><pre>{esc(json.dumps(report['protocol'],indent=2))}</pre></details></html>'''
    Path(destination).write_text(text, encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--study', type=Path, required=True)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--baseline', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    evaluate(a.study, a.run, a.baseline, a.output)

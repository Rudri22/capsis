"""Publish aggregate research summaries without copying student-level results.

Reads existing private local-output evidence. Source data, fitted models,
request-level predictions and review sheets are deliberately not published.
"""
import _paths
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import pandas as pd

ROOT = _paths.ROOT
PRIVATE_KEYS = {'request_id', 'student', 'student_id', 'pseudonym',
                'recorded_placed_crn', 'proposed_crn', 'reviewer_assessment'}
PRIVATE_ID = re.compile(r'\b(?:202520|202610|202620|202710)-\d{4}\b|\bS-\d{4,}\b')


def assert_aggregate(value):
    if isinstance(value, dict):
        if set(value) & PRIVATE_KEYS:
            raise ValueError('Request/student-level fields cannot enter aggregate publication')
        for child in value.values():
            assert_aggregate(child)
    elif isinstance(value, list):
        for child in value:
            assert_aggregate(child)
    elif isinstance(value, str) and PRIVATE_ID.search(value):
        raise ValueError('Individual request/student identifiers cannot enter aggregate publication')


def publish(evidence, destination):
    evidence, destination = Path(evidence), Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    sources = {}
    def load(relative):
        path = evidence/relative
        sources[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
        return json.loads(path.read_text(encoding='utf-8'))
    def save(name, value):
        assert_aggregate(value)
        (destination/name).parent.mkdir(parents=True, exist_ok=True)
        (destination/name).write_text(json.dumps(value, indent=2)+'\n', encoding='utf-8', newline='\n')

    latest_relative='allocator-review-fixes/report/allocator-review-summary.json'
    latest=None
    if (evidence/latest_relative).exists():
        latest=load(latest_relative)
        save('allocator-review-summary.json',latest)
        review_text=(evidence/'allocator-review-fixes/report/ALLOCATOR_REVIEW.md').read_text(encoding='utf-8')
        if PRIVATE_ID.search(review_text):raise ValueError('Review note contains an individual identifier')
        (destination.parent/'docs/ALLOCATOR_REVIEW.md').write_text(review_text,encoding='utf-8',newline='\n')

    category = load('category-audit-v3/category_audit.json')
    category = {k: category[k] for k in ('training_requests', 'fall_requests', 'request_time_confirmation',
        'reference', 'training_by_term', 'focus_courses', 'course_history', 'models', 'limitations')}
    save('category-analysis.json', category)
    depth = load('depth-five-comparison/report-v2/depth_comparison.json')
    depth = {k: depth[k] for k in ('protocol', 'request_time_confirmation', 'capacity_basis',
        'capacity_reconciliation', 'summary', 'changes', 'controls', 'notes')}
    save('depth-comparison.json', depth)
    study = load('tree-improvement/study_summary.json')
    study['notes'] = [n for n in study['notes'] if 'request-time provenance limitations' not in n]
    study['request_time_confirmation'] = category['request_time_confirmation']
    study['scope_notice'] = 'The room gaps in this earlier study use a 23-course diagnostic. Do not compare their absolute values with the later 21-course depth comparison.'
    save('training-experiments.json', study)
    current = load('category-audit-comparison-v1/comparison.json')
    save('four-configurations.json', {k: current[k] for k in ('configurations', 'category_reference',
        'request_time_confirmation', 'changes', 'capacity_basis', 'capacity_reconciliation', 'feature_changes', 'balance_scope')})
    save('source-and-capacity-status.json', dict(
        training_requests=930, training_students=470, fall_requests=188, fall_students=145,
        original_unresolved_source_matches=24, additional_resolved=22,
        matched_training_requests=928, remaining_ambiguous=2,
        policy='No source identity is guessed. All approved rows remain in training; unavailable fields remain unknown.',
        request_time_confirmation=category['request_time_confirmation'],
        capacity_correction='Archived enrollment minus only distinct selected-cohort recorded seats; protect all other students, preserve negative-estimate flags and check overlapping rooms.',
        earlier_allocations='The all-override-subtraction replay was superseded after the capacity-population correction.'))

    # Keep unsuccessful searches and development protocols, not only winners.
    for phase in ('original', 'updated', 'temporal-original', 'temporal-updated'):
        folder = evidence/'tree-improvement'/phase/'models'
        for path in sorted(folder.glob('*.json')):
            data = load(str(path.relative_to(evidence)).replace('\\', '/'))
            save(f'searches/{phase}/{path.name}', data)
    save('searches/forward-audit.json', load('tree-improvement/forward-audit/temporal_validation.json'))

    # This comparator bypasses category review triggers and is not a replacement.
    a = pd.read_csv(evidence/'capacity-corrected/updated/fall_34_system_results.csv', dtype=str, keep_default_na=False).set_index('request_id')
    b = pd.read_csv(evidence/'tree-improvement/allocator-baseline/results/fall_34_system_results.csv', dtype=str, keep_default_na=False).set_index('request_id')
    if not a.index.equals(b.index):
        raise ValueError('Comparator cohort differs')
    gained = a.proposed_crn.eq('') & b.proposed_crn.ne('')
    save('constant-category-diagnostic.json', dict(
        role='Experimental diagnostic; not a model replacement or a recommendation to bypass staff review.',
        requests=len(a), additional_suggestions=int(gained.sum()),
        lost_suggestions=int((a.proposed_crn.ne('') & b.proposed_crn.eq('')).sum()),
        changed_sections_with_suggestions_in_both=int((a.proposed_crn.ne('') & b.proposed_crn.ne('') & a.proposed_crn.ne(b.proposed_crn)).sum()),
        additional_suggestions_original_categories=dict(Counter(a.loc[gained, 'tree_prediction'])),
        caveat='The comparator replaces learned categories, including rejection/new-section review triggers. Extra suggestions require the original staff review. No benefit from changing the role of the tree is established.'))

    old = load('final-comparison/report/comparison.json')
    save('superseded/earlier-four-configurations.json', dict(
        status='SUPERSEDED allocation and capacity counts; historical diagnostic only. Do not use to choose the model.',
        reason='Earlier subtraction removed all used override holders, while proposals covered only the selected cohort.',
        configurations=old['configurations']))
    department_old = load('department-study-verified/department_comparison.json')
    save('superseded/earlier-department-comparison.json', dict(
        status='SUPERSEDED allocation and capacity counts; historical diagnostic only.',
        summary=department_old['summary']))
    save('evidence-manifest.json', dict(source_sha256=sources,
        publication='Aggregate summaries only; individual request rows, identity mappings, fitted models and student-level files remain local.',
        verification='System/experiment checks and unchanged-data fingerprints are verified before the organization commit.'))

    # Markdown is the primary review surface, directly readable on GitHub.
    lines = ['# Experimental analysis and code', '',
        'Rudy can use this page to assess the model before Karen chooses the final configuration. '
        'This folder is kept on `last-and-final` temporarily. It contains the experiments and aggregate analysis; '
        'the [system](../last-and-final-system/README.md) and [data](../last_final_data/README.md) remain separate. '
        'The system does not import this folder, so it can be removed after model selection.', '',
        '**No final replacement has been selected.** All experiments use the approved 930 training requests '
        'and the same 188 Fall requests from 145 students. Fall was previously examined, so these are retrospective '
        'development comparisons. '+category['request_time_confirmation'], '',
        '## Reading guide', '',
        '- [Four configurations and reference scores](analysis/four-configurations.json)',
        '- [Category errors, per-category scores, exact leaf evidence and matched-depth checks](analysis/category-analysis.json)',
        '- [Both training experiments, including unsuccessful results](analysis/training-experiments.json)',
        '- [Full-system fixed-depth comparison, gains/losses and room-balance scope](analysis/depth-comparison.json)',
        '- [Source reconciliation and capacity correction](analysis/source-and-capacity-status.json)',
        '- [Constant-category diagnostic and its review-policy limitations](analysis/constant-category-diagnostic.json)',
        '- [All training searches and protocols](analysis/searches/)',
        '- [Historical inspection, plotting and workspace utilities](archive/workspace-utilities/README.md)',
        '- [Superseded results, clearly marked historical](analysis/superseded/)',
        '- [Source fingerprints and publication scope](analysis/evidence-manifest.json)', '',
        '## Category predictions on the same 188 requests', '',
        '| Predictor | Category matches | Alternatives recognized | New-section cases recognized |',
        '| --- | ---: | ---: | ---: |']
    for key, item in category['models'].items():
        v = item['fall']
        lines.append(f'| {key} | {v["correct"]}/188 ({v["accuracy"]:.1%}) | {v["per_category"]["another section"]["correct"]}/46 | {v["per_category"]["new section"]["correct"]}/7 |')
    ref = category['reference']['evaluation']
    lines += [f'| Training-majority reference | {ref["correct"]}/188 ({ref["accuracy"]:.1%}) | 0/46 | 0/7 |', '',
        'The reference always predicts requested section, selected from training labels only. It does not allocate '
        'or approve seats. The 34-input baselines use depth four; the 11-input baselines use depth five, so their '
        'difference cannot be attributed to input count alone. The updated 34 tree groups 43 of the 46 alternative '
        'cases in one leaf dominated by requested-section training labels. All seven recorded new-section cases '
        'concern EECE 435L; its 37 training examples contain no new-section decisions. These facts explain observed '
        'behavior without proving a replacement.', '',
        '## Earlier fixed-depth full-system comparison before allocator fixes', '',
        'Only maximum depth changes from four to five for the 34-input candidates. Leaf size, weighting, '
        'threshold and allocator rules remain fixed. Both 11-input controls reproduced their saved categories, '
        'section suggestions and review explanations.', '',
        '| Plan | Course suggestions / department placements | Requested-section matches | Students with all selected requests suggested / placed | Room gap in points | Staff reviews | New-section flags |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for key, v in depth['summary'].items():
        lines.append(f'| {key} | {v["course_suggestions"]} | {v["requested_section_suggestions"]} | {v["students_with_all_selected_requests_suggested"]} | {v["balance"]["physical_room_gap"]*100:.2f} | {v["staff_reviews"] if v["staff_reviews"] is not None else "—"} | {v["new_section_predictions"] if v["new_section_predictions"] is not None else "7 recorded placements"} |')
    lines += ['', 'Model numbers are suggestions, while department numbers are recorded placements. Preferences '
        'are verifiable for 180 requests. Room balance averages the same **21 complete multi-section courses**; '
        'lower is more even. EECE 380 and EECE 435L are excluded from that room mean because additional archived '
        'sections retain flagged negative original estimates. Their requests remain in every request/student count. '
        'These absolute room gaps must not be compared directly with the older 23-course diagnostic below.', '',
        'The updated deeper tree gains course suggestions for five requests and loses them for four, which receive '
        'staff review. It gains nine requested-section matches and loses 32, a net decrease of 23. '
        'Of those 32 losses, three move to new-section review and 29 still receive another existing section. '
        'A small balance improvement does not establish that this tradeoff benefits students.', '',
        '**New-section flags are requests, not sections opened.** The current updated 34 tree flags three '
        'EECE 655L requests. The deeper tree also flags five EECE 455 requests. Historically, staff placed '
        'all eight in existing sections: all five EECE 455 requests received their requested section; '
        'two EECE 655L requests received their requested section and one received another section. '
        'Staff must judge whether opening a section is justified.', '',
        '## Earlier training experiments', '',
        'Phase 1 used nested student-grouped selection across 144 settings per schema/input version. '
        'Phase 2 used chronological training-term development selection with overlapping students purged. '
        'All results, including failed guardrails and unsuccessful candidates, are retained. '
        'Improved development scores did not establish a clear replacement on Fall.', '',
        '| Experiment / configuration | Category agreement | Course suggestions / dept. placements | Preferred sections | Room gap in points, 23-course diagnostic |',
        '| --- | ---: | ---: | ---: | ---: |']
    for key, v in study['summary'].items():
        metric = v.get('tree_metrics')
        lines.append(f'| {key} | {metric["accuracy"]:.1%} | {v["proposals"]} | {v["verifiable_requested_sections"]} | {v["physical_room_gap"]*100:.2f} |' if metric else
                     f'| {key} | — | {v["proposals"]} | {v["verifiable_requested_sections"]} | {v["physical_room_gap"]*100:.2f} |')
    lines += ['', 'The constant-category comparator in this table is an experimental diagnostic. It bypasses '
        'learned categories, including review triggers. Its suggestions are not approved placements, and no '
        'benefit from changing the tree role has been established. The original review requirements must remain.', '',
        '## What Rudy should assess', '',
        'Compare course access, requested-section fulfillment, acceptable alternatives, room balance, new-section '
        'need and review workload together. A historical category mismatch does not by itself establish a better '
        'or worse recommendation. The two unresolved training identities and existing missing fields remain '
        'unknown. Every modeled main and historical-expansion plan passed the recorded remaining-room checks; '
        'no actual registration or section opening was executed.', '',
        'Individual request predictions, review sheets, identity mappings and fitted experimental models are '
        'kept in ignored `local-output/` and are not committed here. Detailed case review can use those files '
        'privately. The source data already in the private repository remains in its existing folder.', '',
        '## Experimental code', '',
        '| Script | Purpose |', '| --- | --- |',
        '| [run_input_comparison.py](scripts/run_input_comparison.py) | Run the four approved schema/input configurations. |',
        '| [compare_input_versions.py](scripts/compare_input_versions.py) | Compare category, allocator and reference results. |',
        '| [tune_trees.py](scripts/tune_trees.py) | Nested student-grouped training selection. |',
        '| [tune_temporal_trees.py](scripts/tune_temporal_trees.py) | Chronological training-term selection. |',
        '| [audit_tree_transfer.py](scripts/audit_tree_transfer.py) | Earlier-to-later transfer checks. |',
        '| [build_allocator_baseline.py](scripts/build_allocator_baseline.py) | Constant-category research comparator. |',
        '| [audit_category_performance.py](scripts/audit_category_performance.py) | Frozen-tree category/leaf investigation. |',
        '| [train_fixed_depth.py](scripts/train_fixed_depth.py) | Fit the fixed depth-five diagnostic. |',
        '| [evaluate_depth_comparison.py](scripts/evaluate_depth_comparison.py) | Full-system depth tradeoff and individual transitions. |',
        '| [evaluate_allocator_review.py](scripts/evaluate_allocator_review.py) | Same-model rerun after the department allocator review. |',
        '| [run_allocator_review.py](scripts/run_allocator_review.py) | Reproduce the review rerun from preserved local evidence and frozen models. |',
        '| [publish_aggregate_analysis.py](scripts/publish_aggregate_analysis.py) | Publish aggregate evidence without student-level rows. |',
        '| [category_evaluation.py](scripts/category_evaluation.py) | Shared category metrics and training-majority reference. |', '',
        'See [training instructions](docs/MODEL_TUNING.md), [category/depth instructions](docs/CATEGORY_EVALUATION.md) '
        'and [experiment tests](tests/). The system instructions are in '
        '[BRANCH_EXECUTION.md](../last-and-final-system/BRANCH_EXECUTION.md).', '',
        '```powershell',
        '.\\.venv\\Scripts\\python.exe experiments/scripts/run_input_comparison.py --output local-output/input-comparison-new',
        '.\\.venv\\Scripts\\python.exe -m pytest last-and-final-system experiments -q',
        '```', '',
        'After model selection, retain the chosen configuration in the system and remove this optional folder. '
        'Do not delete source data or change model paths merely to clean the repository.', '']
    if latest is not None:
        section=['## Latest allocator review rerun','',
            '**Start with the [allocator-fix report](docs/ALLOCATOR_REVIEW.md).** It addresses the three '
            'department blockers and reruns the same four frozen models on the same 188 requests. '
            'All four main plans have zero observed overlaps between new proposals, with no individual '
            'course-suggestion gains or losses. Staff review of the corrected allocator is pending; no model is selected.','',
            '| Updated inputs | Course suggestions | Room gap in points | Requested-section suggestions | Students with combined new-proposal overlaps |',
            '| --- | ---: | ---: | ---: | ---: |']
        for phase in ('before','after'):
            for n in ('34','11'):
                key=f'{phase}/updated-{n}';v=latest['summary'][key]
                section.append(f'| {key} | {v["course_suggestions"]} | {v["balance"]["physical_room_gap"]*100:.2f} | {v["requested_section_suggestions"]} | {v["combined_timetable"]["students_with_overlaps"]} |')
        section += ['', '[Aggregate fix/rerun evidence](analysis/allocator-review-summary.json). '
            'Room gaps use the same 21-course inventory. The earlier allocation studies below are retained '
            'as **pre-fix research history**; their model predictions remain unchanged. New student-level '
            'review sheets remain local.','']
        lines[6:6]=section
    text = '\n'.join(lines)
    if PRIVATE_ID.search(text):
        raise ValueError('Review page contains an individual identifier')
    (destination.parent/'README.md').write_text(text, encoding='utf-8', newline='\n')
    print('Published aggregate experimental analysis and GitHub review page; no request-level rows copied.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--evidence', type=Path, default=ROOT/'local-output')
    p.add_argument('--output', type=Path, default=ROOT/'experiments/analysis')
    a = p.parse_args()
    publish(a.evidence, a.output)

"""Explain frozen trees' category errors and reproduce the majority reference.

Uses saved approved models without changing them. Depth checks use only the
930 training requests and the original grouped development folds. No model is
selected, replaced or saved. Student-level audit outputs must stay out of Git.
"""

import _paths  # Resolve the independent system without moving its files.
import argparse
from collections import Counter
import hashlib
import html
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier

from category_evaluation import LABELS, REQUEST_TIME_CONFIRMATION, category_metrics, majority_reference
from decision_tree_model import Encoder, recommend
from prepare_fall_tree_inputs import digest, validate
from train_from_organized import ROOT, TRAINING, EXPECTED_SHA256, grouped_folds
from validate_updated_inputs import load_updated

TARGETS = ('another section', 'new section')


def source_name(path):
    path = Path(path).resolve()
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


def leaf_paths(tree, names):
    parents = {}
    for node in range(tree.tree_.node_count):
        for child, left in ((tree.tree_.children_left[node], True),
                            (tree.tree_.children_right[node], False)):
            if child >= 0:
                parents[child] = node, left
    paths = {}
    for leaf in np.flatnonzero(tree.tree_.children_left == -1):
        path, node = [], int(leaf)
        while node in parents:
            parent, left = parents[node]
            path.append(dict(feature=str(names[tree.tree_.feature[parent]]),
                operator='<=' if left else '>', threshold=float(tree.tree_.threshold[parent]),
                missing_follows_this_branch=bool(tree.tree_.missing_go_to_left[parent]) == left))
            node = parent
        paths[int(leaf)] = list(reversed(path))
    return paths


def inspect_artifact(artifact, training, fall):
    encoder, tree = artifact['encoder'], artifact['tree']
    train_x, fall_x = encoder.transform(training), encoder.transform(fall)
    train_leaf, fall_leaf = tree.apply(train_x), tree.apply(fall_x)
    predicted = recommend(tree, fall_x, threshold=artifact['new_section_threshold'])
    train_prediction = recommend(tree, train_x, threshold=artifact['new_section_threshold'])
    raw = tree.predict(fall_x)
    probabilities = tree.predict_proba(fall_x)
    paths = leaf_paths(tree, train_x.columns)
    leaves = []
    for leaf in sorted(set(map(int, fall_leaf))):
        train_rows, fall_rows = training[train_leaf == leaf], fall[fall_leaf == leaf]
        leaves.append(dict(leaf=leaf, path=paths[leaf],
            training_labels=dict(Counter(train_rows.decision)),
            training_terms={str(term): dict(Counter(g.decision)) for term, g in train_rows.groupby('term_code')},
            fall_labels=dict(Counter(fall_rows.decision)),
            fall_predictions=dict(Counter(predicted[fall_leaf == leaf]))))
    threshold_check = {}
    for label in TARGETS:
        mask = fall.decision.eq(label).to_numpy()
        p = probabilities[mask, list(tree.classes_).index(label)] if label in tree.classes_ else np.zeros(int(mask.sum()))
        threshold_check[label] = dict(actual=int(mask.sum()),
            correct_with_stored_rule=int(np.sum(predicted[mask] == label)),
            correct_with_raw_argmax=int(np.sum(raw[mask] == label)),
            model_probability_min=float(p.min()) if len(p) else None,
            model_probability_max=float(p.max()) if len(p) else None)
    return dict(depth=tree.get_depth(), new_section_threshold=artifact['new_section_threshold'],
        training_resubstitution=category_metrics(training.decision, train_prediction),
        fall=category_metrics(fall.decision, predicted), leaves=leaves,
        threshold_check=threshold_check), predicted, fall_leaf, probabilities


def depth_diagnostics(training, columns, expected_scores):
    """Reproduce existing depth search; all preprocessing fits inside each fold."""
    folds = grouped_folds(training)
    result = {}
    for depth in (2, 3, 4, 5):
        predictions = np.empty(len(training), dtype=object)
        for train_idx, valid_idx in folds:
            train, valid = training.iloc[train_idx], training.iloc[valid_idx]
            encoder = Encoder().fit(train, columns)
            tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, random_state=0)
            tree.fit(encoder.transform(train), train.decision)
            predictions[valid_idx] = recommend(tree, encoder.transform(valid))
        item = category_metrics(training.decision, predictions)
        if abs(item['accuracy'] - expected_scores[str(depth)]) > 1e-12:
            raise ValueError('Grouped development scores differ from saved model metadata')
        result[str(depth)] = item
    return result


def audit(run, updated, original_results, updated_results, output):
    run, updated, original_results, updated_results, output = (
        Path(p).resolve() for p in (run, updated, original_results, updated_results, output))
    output.mkdir(parents=True, exist_ok=False)
    if hashlib.sha256(TRAINING.read_bytes().replace(b'\r\n', b'\n')).hexdigest() != EXPECTED_SHA256:
        raise ValueError('Approved training data changed')
    validate(ROOT, run/'sources/clean', run/'last_final')
    feature_manifest = json.loads((run/'features/manifest.json').read_text())
    for name, expected in feature_manifest['outputs'].items():
        if digest(run/'features'/name) != expected:
            raise ValueError('Saved Fall preparation changed')
    train = pd.read_csv(TRAINING, dtype={'request_id': str, 'student': str}).set_index('request_id')
    fall = pd.read_pickle(run/'features/fall_tree_inputs.pkl')
    if len(train) != 930 or len(fall) != 188 or not train.index.is_unique or not fall.index.is_unique:
        raise ValueError('Expected the approved 930 training and 188 Fall requests')
    tables = {'original': (train, fall), 'updated': (
        load_updated(updated, 'training', train, ROOT),
        load_updated(updated, 'fall', fall, ROOT, run=run))}
    report = dict(training_requests=len(train), fall_requests=len(fall),
        request_time_confirmation=REQUEST_TIME_CONFIRMATION,
        scope='Frozen category predictions only. No allocator, approval policy, label, feature or fitted model is changed.',
        reference=majority_reference(train.decision, fall.decision),
        training_by_term={str(term): dict(Counter(g.decision)) for term, g in train.groupby('term_code')},
        focus_courses={label: dict(Counter(fall.loc[fall.decision.eq(label), 'course'])) for label in TARGETS},
        course_history={course: dict(
            training_labels=dict(Counter(train.loc[train.course.eq(course), 'decision'])),
            training_by_term={str(term): dict(Counter(g.decision)) for term, g in train[train.course.eq(course)].groupby('term_code')},
            fall_labels=dict(Counter(fall.loc[fall.course.eq(course), 'decision'])))
            for course in sorted(set(fall.loc[fall.decision.isin(TARGETS), 'course']))},
        models={}, source_sha256={str(TRAINING.relative_to(ROOT)): digest(TRAINING)},
        limitations=[
            'Fall was previously examined; this audit is explanatory and is not an untouched test.',
            'Development folds below were used in the original depth selection; their scores are not independent test estimates.',
            'Request-time availability is staff-confirmed. Missing entries, incomplete schedules and the two unresolved source identities remain unknown.',
            'Training-leaf label fractions are model outputs, not calibrated probabilities of staff acceptance.',
            'Historical category agreement is distinct from placement quality, room balance and staff acceptance.',
            'No conclusion about changing the role of the tree is made.'])
    cases, reference_rows = [], None
    for version, (training, evaluation) in tables.items():
        model_dir = run/'models' if version == 'original' else updated/'models'
        meta = json.loads((model_dir/'training_metadata.json').read_text())
        if meta['training_sha256'] != digest(TRAINING) or meta.get('feature_version') != version:
            raise ValueError('Model training provenance differs')
        if version == 'updated' and meta['updated_manifest_sha256'] != digest(updated/'manifest.json'):
            raise ValueError('Updated model preparation differs')
        for n in ('34', '11'):
            key = f'{version}-{n}'
            model_file = model_dir/meta['models'][n]['model_file']
            if digest(model_file) != meta['models'][n]['model_sha256']:
                raise ValueError('A frozen model changed')
            artifact = joblib.load(model_file)
            result_file = (original_results if version == 'original' else updated_results)/f'fall_{n}_system_results.csv'
            results = pd.read_csv(result_file, dtype=str, keep_default_na=False).set_index('request_id')
            if not results.index.equals(evaluation.index) or not np.array_equal(results.recorded_tree_label, evaluation.decision):
                raise ValueError('Saved labels or ordered requests differ')
            source_fields = ['student', 'course', 'recorded_tree_label', 'recorded_placed_crn']
            if reference_rows is None:
                reference_rows = results[source_fields]
            elif not results[source_fields].equals(reference_rows):
                raise ValueError('Configurations use different source facts')
            item, predicted, leaves, probabilities = inspect_artifact(artifact, training, evaluation)
            if not np.array_equal(predicted, results.tree_prediction):
                raise ValueError('Frozen predictions differ from the saved replay')
            item['development_by_depth'] = depth_diagnostics(training, artifact['inputs'], meta['models'][n]['grouped_validation_accuracy_by_depth'])
            report['models'][key] = item
            for path in (model_file, result_file, model_dir/'training_metadata.json'):
                report['source_sha256'][source_name(path)] = digest(path)
            for i, (rid, row) in enumerate(results.iterrows()):
                if row.recorded_tree_label not in TARGETS and predicted[i] not in TARGETS:
                    continue
                cases.append(dict(configuration=key, request_id=rid, course=row.course,
                    recorded_category=row.recorded_tree_label, predicted_category=predicted[i],
                    category_matches=bool(row.recorded_tree_label == predicted[i]), leaf=int(leaves[i]),
                    another_section_model_fraction=float(probabilities[i, list(artifact['tree'].classes_).index('another section')]),
                    new_section_model_fraction=float(probabilities[i, list(artifact['tree'].classes_).index('new section')]),
                    proposed_crn=row.proposed_crn, staff_review=row.staff_review,
                    recorded_crn=row.recorded_placed_crn,
                    reviewer_assessment='', reviewer_reason=''))
            print(f'Verified {key}: frozen predictions, leaf evidence and grouped depth scores', flush=True)
    (output/'category_audit.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    pd.DataFrame(cases).to_csv(output/'category_case_review.csv', index=False)
    render(report, cases, output/'CAP-SIS-category-audit.html')
    return report


def render(report, cases, destination):
    esc = lambda v: html.escape(str(v))
    pct = lambda v: f'{v:.1%}'
    def table(headers, rows):
        return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+esc(c)+'</th>' for c in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(c)+'</td>' for c in row)+'</tr>' for row in rows)+'</tbody></table></div>'
    summaries, category_rows, depth_rows, leaf_details = [], [], [], []
    all_metrics = {k: v['fall'] for k, v in report['models'].items()}
    all_metrics['Training-majority reference'] = report['reference']['evaluation']
    for key, v in all_metrics.items():
        summaries.append([key, f'{v["correct"]}/188 ({pct(v["accuracy"])})', pct(v['balanced_accuracy']), f'{v["macro_f1"]:.3f}',
            f'{v["per_category"]["another section"]["correct"]}/46', f'{v["per_category"]["new section"]["correct"]}/7'])
        for label, c in v['per_category'].items():
            category_rows.append([key, label, c['actual'], c['predicted'], c['correct'], pct(c['precision']), pct(c['recall']), f'{c["f1"]:.3f}'])
    for key, v in report['models'].items():
        for depth, m in v['development_by_depth'].items():
            depth_rows.append([key, depth+(' (selected)' if int(depth) == v['depth'] else ''), f'{m["correct"]}/930 ({pct(m["accuracy"])})',
                f'{m["per_category"]["another section"]["correct"]}/209', f'{m["per_category"]["new section"]["correct"]}/155', f'{m["macro_f1"]:.3f}'])
        for leaf in v['leaves']:
            if not any(leaf['fall_labels'].get(label, 0) for label in TARGETS):
                continue
            route = ' AND '.join(f'{p["feature"]} {p["operator"]} {p["threshold"]:.6g}'+(' [or missing]' if p['missing_follows_this_branch'] else '') for p in leaf['path'])
            leaf_details.append(f'<details><summary>{esc(key)} · leaf {leaf["leaf"]} · recorded alternatives {leaf["fall_labels"].get("another section",0)}, new-section cases {leaf["fall_labels"].get("new section",0)}</summary><p>{esc(route)}</p><p>Training labels: {esc(leaf["training_labels"])}. Fall labels: {esc(leaf["fall_labels"])}. Predictions: {esc(leaf["fall_predictions"])}.</p></details>')
    updated = report['models']['updated-34']
    missed_leaf = max(updated['leaves'], key=lambda v: v['fall_labels'].get('another section', 0))
    new_courses = ', '.join(f'{k}: {v}' for k, v in report['focus_courses']['new section'].items())
    new_history = ' '.join(f'{course} has {sum(report["course_history"][course]["training_labels"].values())} training cases: {report["course_history"][course]["training_labels"]}.' for course in report['focus_courses']['new section'])
    case_rows = ''.join(f'<tr data-config="{esc(c["configuration"])}" data-match="{str(c["category_matches"]).lower()}">'+''.join('<td>'+esc(c[k])+'</td>' for k in ('configuration','request_id','course','recorded_category','predicted_category','leaf','proposed_crn','staff_review'))+'</tr>' for c in cases)
    matrices = ''.join('<details><summary>'+esc(k)+': confusion matrix</summary>'+table(['Recorded / predicted', *LABELS], [[lab, *row] for lab, row in zip(LABELS, v['confusion_matrix'])])+'</details>' for k, v in all_metrics.items())
    threshold_rows = [[k, v['threshold_check']['new section']['correct_with_stored_rule'], v['threshold_check']['new section']['correct_with_raw_argmax'], pct(v['threshold_check']['new section']['model_probability_max'])] for k, v in report['models'].items()]
    text = f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>CAP-SIS category audit</title>
<style>body{{font:16px system-ui,sans-serif;background:#f6f9f9;color:#1e363c;max-width:1400px;margin:32px auto;padding:0 24px;line-height:1.5}}h1,h2{{color:#095d65}}table{{border-collapse:collapse;background:white;width:100%;margin:16px 0}}th,td{{border:1px solid #ccdadd;padding:10px;text-align:left;vertical-align:top}}thead{{background:#e2efef}}.scroll{{overflow:auto}}.note{{background:#fff1d5;padding:16px}}details{{background:white;padding:12px;margin:12px 0}}summary{{cursor:pointer;font-weight:600}}select,input{{font:inherit;padding:8px;margin:8px}}@media print{{input,select{{display:none}}}}</style>
<h1>CAP-SIS: category performance and reference score</h1><p>Prepared 30 November 2026. Same 930 training requests and 188 Fall requests; four frozen trees. {esc(report['request_time_confirmation'])}</p>
<p class="note">This audit evaluates category predictions. A predicted category, a section suggestion and a staff-approved placement are different outcomes. No fitted model, allocator policy or student registration was changed. This private report includes request-level details.</p>
<h2>Category agreement on the same 188 requests</h2>{table(['Configuration','Overall agreement','Balanced accuracy','Macro F1','Alternatives recognized','New-section cases recognized'],summaries)}
<p>The reference always predicts <b>{esc(report['reference']['category'])}</b>, selected from the training labels ({esc(report['reference']['training_counts'])}). It was not chosen using Fall outcomes. It has no allocator or approval result. Balanced accuracy averages the four category recalls; macro F1 weights categories equally.</p>
<h2>What explains the missed categories?</h2><ol>
<li><b>Alternatives are merged with requested-section examples.</b> Updated 34 leaf {missed_leaf['leaf']} contains {missed_leaf['fall_labels'].get('another section',0)} of the 46 recorded alternative-section cases. Its training counts are {esc(missed_leaf['training_labels'])}; requested section wins in this group. The leaf evidence below gives the exact input conditions.</li>
<li><b>Input count and tree depth differ.</b> Both 34-input baselines selected depth 4, while both 11-input baselines selected depth 5. Their Fall difference cannot be attributed to input count alone. Matched-depth training checks below show how recognition changes before looking at Fall outcomes.</li>
<li><b>The seven new-section examples concern one course.</b> {esc(new_courses)}. {esc(new_history)} They enter leaves dominated by other labels. This is a specific course pattern, not seven independent courses. The table below compares the stored 0.70 new-section rule with ordinary maximum-probability classification. A tree whose highest new-section fraction for these cases is below 0.50 cannot recognize them merely by lowering 0.70 to 0.50.</li>
<li><b>Accuracy alone hides the tradeoff.</b> The existing baseline selects depth by overall grouped development accuracy. More alternatives recognized at another depth can coincide with fewer new-section cases recognized or more mistakes elsewhere. Previous tuning did not establish a replacement; no new model is selected here.</li></ol>
{table(['Frozen tree','New-section correct: stored rule','New-section correct: raw argmax','Highest new-section model fraction among the seven'],threshold_rows)}
<h2>Training-only checks at the same depths</h2><p>These reproduce the original student-grouped development folds and all four original depth candidates. Encoders fit on each training fold only. Every accuracy was checked against the saved training metadata. These folds participated in model selection, so their scores are development evidence, not independent test results.</p>
{table(['Configuration','Depth','Development agreement','Alternatives recognized','New-section cases recognized','Macro F1'],depth_rows)}
<h2>All categories, including false alarms</h2><p>Recall is the share of recorded cases recognized. Precision is the share of predictions matching the recorded category. Undefined precision is reported as zero.</p>
{table(['Configuration','Category','Recorded cases','Predicted cases','Correct','Precision','Recall','F1'],category_rows)}{matrices}
<h2>Exact tree groups behind the errors</h2><p>Leaves are the final groups reached through the listed decisions. “Or missing” records the tree's learned missing-value branch; it does not turn an unknown input into verified evidence. Model fractions describe training leaf composition, not calibrated staff-acceptance probabilities.</p>{''.join(leaf_details)}
<h2>Private case review</h2><p>Includes recorded alternative/new-section cases and any other request predicted in either category. The CSV has blank assessment and reason columns for review. Proposed CRNs and review explanations are preserved from the corrected replay.</p>
<input id="search" placeholder="Search course, request or reason" aria-label="Search cases"><select id="configuration" aria-label="Configuration"><option value="all">All configurations</option>{''.join('<option>'+esc(k)+'</option>' for k in report['models'])}</select><select id="matches" aria-label="Agreement"><option value="all">All cases</option><option value="false">Category mismatches only</option></select><span id="count"></span>
<div class="scroll"><table id="cases"><thead><tr>{''.join('<th>'+esc(k)+'</th>' for k in ['Configuration','Request','Course','Recorded category','Predicted category','Leaf','Suggested CRN','Staff review'])}</tr></thead><tbody>{case_rows}</tbody></table></div>
<h2>Interpretation and next decisions</h2><ul>{''.join('<li>'+esc(v)+'</li>' for v in report['limitations'])}</ul><p>The next model-improvement experiment should judge category recognition and overall errors together, with training-only selection and an independent later evaluation. This report provides diagnostic evidence; it does not claim the existing features are wrong or the historical staff decisions should be changed.</p>
<script>function filter(){{let q=document.getElementById('search').value.toLowerCase(),c=document.getElementById('configuration').value,m=document.getElementById('matches').value,n=0;document.querySelectorAll('#cases tbody tr').forEach(r=>{{let show=r.textContent.toLowerCase().includes(q)&&(c==='all'||r.dataset.config===c)&&(m==='all'||r.dataset.match===m);r.hidden=!show;if(show)n++}});document.getElementById('count').textContent=n+' configuration/case rows'}}['search','configuration','matches'].forEach(id=>document.getElementById(id).addEventListener('input',filter));filter();</script></html>'''
    Path(destination).write_text(text, encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--updated-inputs', type=Path, required=True)
    p.add_argument('--original-results', type=Path, required=True)
    p.add_argument('--updated-results', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    audit(a.run, a.updated_inputs, a.original_results, a.updated_results, a.output)

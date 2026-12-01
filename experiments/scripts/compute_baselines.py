"""Compute all baselines for the selected 11-input model, in one place.

Two families, all on the same 930 training / 188 Fall requests:
  A. Category baselines  - trivial and reference predictors vs the tree's
     decision-type accuracy (requested / another / new section / rejected).
  B. Model comparison    - the interpretable decision tree vs gradient boosting
     (tuned) and random forest, reported in-sample (grouped CV) and on the
     held-out Fall term, to show the interpretability trade-off.

The allocator-only "baseline" is deliberately excluded: the allocator is a
downstream extension that only receives another-section requests and jokers,
never a standalone decider, so it is not a logical comparison.

Writes category-baselines.csv, model-comparison.csv and baselines-summary.json.
Reads the prepared updated inputs and competition features; no pushing.
"""
import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings('ignore')
import _paths  # noqa: F401
from decision_tree_model import Encoder, recommend
from model_selection import BASE_INPUTS, COMPETITION_INPUTS, SELECTED_INPUTS
from validate_updated_inputs import load_updated
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.model_selection import StratifiedGroupKFold, GridSearchCV

ROOT = _paths.ROOT
CATS = ['requested section', 'another section', 'new section', 'rejected']


def load(updated, run, comp):
    orig = pd.read_csv(ROOT / 'last_final_data/34 input clean data.csv',
                       dtype={'request_id': str, 'student': str}).set_index('request_id')
    train = load_updated(updated, 'training', orig, ROOT)
    fall = load_updated(updated, 'fall', pd.read_pickle(run / 'features/fall_tree_inputs.pkl'), ROOT, run=run)
    ct = pd.read_csv(comp / 'training-competition-features.csv', dtype={'request_id': str}).set_index('request_id')
    cf = pd.read_csv(comp / 'fall-competition-features.csv', dtype={'request_id': str}).set_index('request_id')
    T = pd.concat([train.drop(columns=COMPETITION_INPUTS, errors='ignore'), ct], axis=1)
    F = pd.concat([fall.drop(columns=COMPETITION_INPUTS, errors='ignore'), cf], axis=1)
    return T, F


def category_baselines(T, F):
    yt, yf = T.decision, F.decision
    n = len(yf)
    rows = []

    def record(name, pred):
        correct = int((pred.values == yf.values).sum())
        rows.append(dict(baseline=name, correct=correct, total=n, accuracy=round(correct / n, 4)))

    record('Always predict requested section (majority)', pd.Series('requested section', index=yf.index))
    p = yt.value_counts(normalize=True)
    exp = sum(p.get(c, 0) * int((yf == c).sum()) for c in CATS)
    rows.append(dict(baseline='Stratified random by training base rate', correct=round(exp, 1),
                     total=n, accuracy=round(exp / n, 4)))
    freq = T.groupby('course').decision.agg(lambda s: s.value_counts().idxmax())
    fc = pd.Series({rid: F.loc[rid, 'course'] for rid in F.index}).map(freq).fillna('requested section')
    record('Most-frequent decision per course (training)', fc)
    return pd.DataFrame(rows)


def encode_keep(encoder_fit, cols):
    X = encoder_fit
    keep = [c for c in X.columns if X[c].dropna().nunique() >= 2]
    return keep


def model_comparison(T, F):
    yt = T.decision.to_numpy(object); yf = F.decision.to_numpy(object); groups = T.student.to_numpy()
    enc = Encoder().fit(T, SELECTED_INPUTS) if False else Encoder().fit(T, BASE_INPUTS + COMPETITION_INPUTS)
    INP = BASE_INPUTS + COMPETITION_INPUTS
    Xt_full = enc.transform(T[INP]); keep = [c for c in Xt_full.columns if Xt_full[c].dropna().nunique() >= 2]
    Xt = Xt_full[keep].to_numpy(float); Xf = enc.transform(F[INP])[keep].to_numpy(float)
    splits = list(StratifiedGroupKFold(5, shuffle=True, random_state=0).split(Xt, yt, groups))

    gs = GridSearchCV(HistGradientBoostingClassifier(random_state=0, early_stopping=False),
                      {'learning_rate': [0.03, 0.06, 0.1], 'max_leaf_nodes': [7, 15, 31],
                       'min_samples_leaf': [5, 20], 'l2_regularization': [0.0, 1.0], 'max_iter': [300]},
                      cv=splits, scoring='accuracy', n_jobs=1).fit(Xt, yt)
    gb_params = gs.best_params_

    makers = {
        'Decision tree (selected, interpretable)':
            lambda X, y, Xv: recommend(DecisionTreeClassifier(max_depth=5, min_samples_leaf=5, random_state=0).fit(X, y), Xv),
        'Gradient boosting (tuned)':
            lambda X, y, Xv: HistGradientBoostingClassifier(random_state=0, **gb_params).fit(X, y).predict(Xv),
        'Random forest':
            lambda X, y, Xv: RandomForestClassifier(n_estimators=400, max_depth=8, min_samples_leaf=3, random_state=0).fit(X, y).predict(Xv),
    }

    def cv_acc(make):
        a = []
        for tr, va in splits:
            a.append((make(Xt[tr], yt[tr], Xt[va]) == yt[va]).mean())
        return float(np.mean(a))

    def chrono(make):
        terms = sorted(T.term_code.astype(str).unique()); a = []
        for term in terms[1:]:
            v = T[T.term_code.astype(str).eq(term)]; e = T[T.term_code.astype(str).lt(term)]
            tr = e[~e.student.isin(set(v.student))]
            en = Encoder().fit(tr, INP); Z = en.transform(tr[INP]); kk = [c for c in Z.columns if Z[c].dropna().nunique() >= 2]
            a.append((make(Z[kk].to_numpy(float), tr.decision.to_numpy(object), en.transform(v[INP])[kk].to_numpy(float))
                      == v.decision.to_numpy(object)).mean())
        return float(np.mean(a))

    rows = []
    for name, make in makers.items():
        pf = make(Xt, yt, Xf)
        correct = int((pf == yf).sum())
        per = {c: f"{int(((pf == c) & (yf == c)).sum())}/{int((yf == c).sum())}" for c in CATS}
        rows.append(dict(model=name, fall_correct=correct, fall_total=len(yf), fall_accuracy=round(correct / len(yf), 4),
                         grouped_cv_accuracy=round(cv_acc(make), 4), earlier_term_accuracy=round(chrono(make), 4),
                         **{f'recall_{c.split()[0]}': per[c] for c in CATS}))
    return pd.DataFrame(rows), gb_params


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--updated-inputs', type=Path, required=True)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--competition', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=True)
    T, F = load(a.updated_inputs.resolve(), a.run.resolve(), a.competition.resolve())

    cat = category_baselines(T, F)

    def tree_on(inputs):
        e = Encoder().fit(T, inputs)
        p = recommend(DecisionTreeClassifier(max_depth=5, min_samples_leaf=5, random_state=0).fit(e.transform(T[inputs]), T.decision),
                      e.transform(F[inputs]))
        return int((p == F.decision.to_numpy(object)).sum())

    prev = tree_on(BASE_INPUTS)  # the earlier model: 11 base inputs, no competition inputs
    sel = tree_on(SELECTED_INPUTS)
    cat = pd.concat([cat, pd.DataFrame([
        dict(baseline='Previous model: 11 base inputs, no competition', correct=prev, total=len(F), accuracy=round(prev / len(F), 4)),
        dict(baseline='Selected 11-input model (decision tree)', correct=sel, total=len(F), accuracy=round(sel / len(F), 4))])],
        ignore_index=True)
    cat = cat.sort_values('accuracy').reset_index(drop=True)
    cat.to_csv(a.output / 'category-baselines.csv', index=False)

    comp, gb_params = model_comparison(T, F)
    comp.to_csv(a.output / 'model-comparison.csv', index=False)

    summary = dict(cohort=dict(training_requests=len(T), fall_requests=len(F),
                               fall_class_mix={c: int((F.decision == c).sum()) for c in CATS}),
                   category_baselines=cat.to_dict('records'),
                   model_comparison=comp.to_dict('records'),
                   gradient_boosting_best_params=gb_params,
                   note='Allocator-only is excluded on purpose: the allocator is a downstream extension (only another-section requests and jokers enter it), not a standalone predictor.')
    (a.output / 'baselines-summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(cat.to_string(index=False)); print(); print(comp.to_string(index=False))


if __name__ == '__main__':
    main()

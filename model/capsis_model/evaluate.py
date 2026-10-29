"""Run the evaluation: every scorer, every fold, scorer-level and system-level (after the optimizer) metrics."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import metrics as M
from .data import REJECT, Tables, folds, load, true_choice
from .features import FEATURES, GRAPH, build_features
from .optimizer import OptimizerConfig, free_seats, solve
from .scorers import GBScorer, RuleBaseline, outcome_class_weights


def make_frame(t: Tables) -> pd.DataFrame:
    """Model-ready rows using only requests whose true action exists in the option set.

    Rejected requests legitimately have no positive option. A placed request with no positive
    option is an option-coverage gap, not a negative example, so it is excluded from training
    and scoring and reported separately by run().
    """
    dec = t.decisions.set_index("request_id")
    train_ids = dec.index[dec["train_default"]]
    o = t.options[t.options["request_id"].isin(train_ids)].copy()
    o["outcome"] = o["request_id"].map(dec["outcome"])

    has_positive = o["label"].eq(1).groupby(o["request_id"]).any()
    rejected = dec["outcome"].eq("rejected")
    usable = has_positive[has_positive].index.union(rejected[rejected].index)
    o = o[o["request_id"].isin(usable)].copy()
    o["label"] = o["label"].fillna(0).astype(int)
    return build_features(o, t.requests)


def scorers(weighting: str = "none"):
    no_graph = [f for f in FEATURES if f not in GRAPH]
    return [
        RuleBaseline(),
        GBScorer(features=no_graph, name="gb_no_graph"),
        GBScorer(name="gb_graph"),
    ]


def _weights(frame: pd.DataFrame, weighting: str):
    if weighting == "class":
        return outcome_class_weights(frame)
    if weighting == "sqrt-class":
        return np.sqrt(outcome_class_weights(frame))
    return None


def _crossfit_scores(
    sc, frame: pd.DataFrame, weighting: str, k: int = 5, seed: int = 0
) -> np.ndarray:
    """Out-of-fold scores: every row scored by a model that never saw that student (SCRUM-10 cross-fitting)."""
    from sklearn.model_selection import GroupKFold

    out = np.zeros(len(frame))
    for tr, va in GroupKFold(n_splits=k).split(frame, groups=frame["student"]):
        f_tr = frame.iloc[tr]
        sc.fit(f_tr, weights=_weights(f_tr, weighting))
        out[va] = sc.score(frame.iloc[va])
    return out


def run(
    clean_dir: str,
    out_dir: str,
    include_final: bool = False,
    cfg: OptimizerConfig | None = None,
    seed: int = 0,
    weighting: str = "none",
) -> dict:
    cfg = cfg or OptimizerConfig()
    t = load(clean_dir)
    frame = make_frame(t)
    truth = true_choice(t.decisions, t.options)
    req_crn = t.requests.set_index("request_id")["requested_crn"].map(
        lambda v: str(int(v)) if pd.notna(v) and str(v).replace(".0", "").isdigit() else None
    )
    true_cls = pd.Series({rid: M.choice_class(c, req_crn.get(rid)) for rid, c in truth.items()})
    results = {"config": vars(cfg) | {"seed": seed, "weighting": weighting}, "folds": []}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    preds_all = []
    for name, train_terms, eval_terms, kind in folds(include_final):
        tr = frame[frame["term_code"].isin(train_terms)]
        ev = frame[frame["term_code"].isin(eval_terms)].copy()
        fold = {
            "name": name,
            "kind": kind,
            "train_terms": train_terms,
            "eval_terms": eval_terms,
            "n_train_requests": int(tr["request_id"].nunique()),
            "n_eval_requests": int(ev["request_id"].nunique()),
            "scorers": {},
        }
        rids = list(dict.fromkeys(ev["request_id"]))
        tru = truth.reindex(rids)
        tcls = true_cls.reindex(rids)

        eval_truth_ids = t.decisions.loc[
            t.decisions["train_default"]
            & t.decisions["term_code"].isin(eval_terms),
            "request_id",
        ]
        full_tru = truth.reindex(eval_truth_ids)
        covered = ~full_tru.fillna("MISSING:NA").str.startswith("MISSING")
        fold["n_eval_requests_total"] = int(len(full_tru))
        fold["n_eval_requests_covered"] = int(covered.sum())
        fold["true_class_counts"] = true_cls.reindex(eval_truth_ids).value_counts().to_dict()
        fold["option_coverage"] = float(covered.mean() * 100) if len(covered) else 0.0
        # staff reference
        fold["staff_resolution"] = float((tru != REJECT).mean() * 100)
        staff_pick = ev[ev["label"] == 1]
        fold["staff_V_time"] = int(
            (pd.to_numeric(staff_pick["clash_minutes"], errors="coerce").fillna(0) > 0).sum()
        )
        system_correct, system_resolved = {}, {}
        for sc in scorers():
            if kind == "dev-crossfit":
                ev["score"] = _crossfit_scores(sc, ev, weighting, seed=seed)
            else:
                sc.fit(tr, weights=_weights(tr, weighting))
                ev["score"] = sc.score(ev)
            # scorer level: best option per request (no reject at this level)
            best = (
                ev.sort_values("score", ascending=False)
                .drop_duplicates("request_id")
                .set_index("request_id")["option_id"]
            )
            placed = tru[tru != REJECT].index
            r = {
                "scorer_agreement_placed": float(
                    M.agreement(best.reindex(placed), tru[placed]).mean() * 100
                ),
                "top3_placed": M.top_k(ev[["request_id", "option_id", "score"]], tru, 3),
            }
            if hasattr(sc, "backend"):
                r["backend"] = sc.backend
            # system level: optimizer per eval term (needs the seat state)
            choices, viol_req = {}, []
            vt = vc = 0
            added = new = 0
            seat_terms = [
                term for term in eval_terms if free_seats(term, t.sections, t.decisions) is not None
            ]
            sys_ok = bool(seat_terms)
            for term in seat_terms:
                fr = free_seats(term, t.sections, t.decisions)
                part = ev[ev["term_code"] == term]
                sol = solve(
                    part,
                    part["score"].to_numpy(),
                    fr,
                    cfg,
                    t.sections[t.sections["term_code"] == term],
                )
                ch = sol[sol["chosen"] == 1].set_index("request_id")["option_id"]
                for rid in part["request_id"].unique():
                    choices[rid] = ch.get(rid, REJECT)
                v = M.violations(sol, fr, cfg.max_added_seats)
                vt += v["V_time"]
                vc += v["V_cap"]
                viol_req.append(v["per_request"])
                added += sum(sol.attrs["added"].values())
                new += len(sol.attrs["new"])
            if sys_ok:
                r["system_terms"] = seat_terms
                rids_s = [x for x in rids if x in choices]
                tru_s, tcls_s = tru.reindex(rids_s), tcls.reindex(rids_s)
                pred = pd.Series(choices).reindex(rids_s).fillna(REJECT)
                vreq = pd.concat(viol_req) if viol_req else pd.Series(dtype=int)
                ok = M.agreement(pred, tru_s)
                res = M.resolution_rate(pred, vreq)
                pc = M.per_class_agreement(pred, tru_s, tcls_s)
                rej = tcls_s == "rejected"
                r.update(
                    {
                        "system_agreement": float(ok.mean() * 100),
                        "resolution_rate": float(res.mean() * 100),
                        "per_class": pc,
                        "reject_recall": float(
                            ((pred == REJECT) & rej).sum() / max(rej.sum(), 1) * 100
                        ),
                        "V_time": vt,
                        "V_cap": vc,
                        "V_acad": None,
                        "seats_added": added,
                        "new_sections": new,
                        "pred_class_counts": pd.Series(
                            {rid: M.choice_class(c, req_crn.get(rid)) for rid, c in pred.items()}
                        )
                        .value_counts()
                        .to_dict(),
                    }
                )
                system_correct[sc.name], system_resolved[sc.name] = ok, res
                preds_all.append(
                    pd.DataFrame(
                        {
                            "fold": name,
                            "scorer": sc.name,
                            "request_id": rids_s,
                            "true": tru_s.to_numpy(),
                            "true_class": tcls_s.to_numpy(),
                            "pred": pred.to_numpy(),
                            "pred_class": [
                                M.choice_class(c, req_crn.get(rid)) for rid, c in pred.items()
                            ],
                        }
                    )
                )
            fold["scorers"][sc.name] = r
        if "rule_baseline" in system_correct:
            for m in [k for k in system_correct if k != "rule_baseline"]:
                agr = M.paired_bootstrap(
                    system_correct["rule_baseline"], system_correct[m], seed=seed
                )
                res = M.paired_bootstrap(
                    system_resolved["rule_baseline"], system_resolved[m], seed=seed
                )
                fold["scorers"][m]["vs_baseline"] = {
                    "agreement": agr,
                    "resolution": res,
                    "mcnemar": M.mcnemar(system_correct["rule_baseline"], system_correct[m]),
                    "wins": M.win_rule(
                        res, agr, fold["scorers"][m]["V_time"] + fold["scorers"][m]["V_cap"]
                    ),
                }
        results["folds"].append(fold)
    if preds_all:
        pd.concat(preds_all).to_csv(out / "predictions.csv", index=False)
    results["feature_importance"] = permutation_importance(
        frame, truth, seed=seed, weighting=weighting
    )
    (out / "metrics.json").write_text(
        json.dumps(
            results, indent=2, default=lambda o: o if not isinstance(o, np.generic) else o.item()
        )
    )
    return results


def permutation_importance(
    frame: pd.DataFrame, truth: pd.Series, seed: int = 0, weighting: str = "none", repeats: int = 3
) -> dict:
    """Drop in exact-section agreement (points) on the dev-forward fold when one feature is shuffled."""
    from .data import DEV_TERMS

    tr = frame[frame["term_code"] == DEV_TERMS[0]]
    ev = frame[frame["term_code"] == DEV_TERMS[1]].copy()
    sc = GBScorer(name="gb_graph", seed=seed).fit(tr, weights=_weights(tr, weighting))
    placed = truth[truth != REJECT].index

    def agr(df):
        df = df.assign(score=sc.score(df))
        best = (
            df.sort_values("score", ascending=False)
            .drop_duplicates("request_id")
            .set_index("request_id")["option_id"]
        )
        ids = [i for i in placed if i in best.index]
        return M.agreement(best.reindex(ids), truth.reindex(ids)).mean() * 100

    base = agr(ev)
    rng = np.random.default_rng(seed)
    out = {}
    for f in sc.features:
        drops = []
        for _ in range(repeats):
            sh = ev.copy()
            sh[f] = rng.permutation(sh[f].to_numpy())
            drops.append(base - agr(sh))
        out[f] = float(np.mean(drops))
    return out

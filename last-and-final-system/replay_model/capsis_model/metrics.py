"""Metrics from the evaluation spec (SCRUM-10 / SCRUM-36). Each works on plain per-request arrays so it can be
unit-tested on the spec's worked example.

Choices are strings: a CRN, "NEW", "REJECT", or "MISSING:<crn>" (staff's section absent from the options).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import binomtest

CLASSES = ["placed_requested", "placed_alternative", "placed_new_section", "rejected"]


def choice_class(choice: str, requested: str | None) -> str:
    if choice == "REJECT":
        return "rejected"
    if choice == "NEW":
        return "placed_new_section"
    if str(choice).startswith("MISSING:"):
        crn = choice.split(":", 1)[1]
        return (
            "placed_requested"
            if requested is not None and crn == str(requested)
            else "placed_alternative"
        )
    return (
        "placed_requested"
        if requested is not None and str(choice) == str(requested)
        else "placed_alternative"
    )


def agreement(pred: pd.Series, true: pd.Series) -> np.ndarray:
    """1 per request if the method chose exactly the option staff chose (same action and same CRN)."""
    p, t = pred.reindex(true.index), true
    return (p.astype(str).to_numpy() == t.astype(str).to_numpy()).astype(int)


def per_class_agreement(pred: pd.Series, true: pd.Series, true_cls: pd.Series) -> dict:
    ok = pd.Series(agreement(pred, true), index=true.index)
    out = {}
    for k in CLASSES:
        m = true_cls == k
        out[k] = float(ok[m].mean() * 100) if m.any() else float("nan")
    vals = [v for v in out.values() if not np.isnan(v)]
    out["macro"] = float(np.mean(vals)) if vals else float("nan")
    return out


def top_k(scores: pd.DataFrame, true: pd.Series, k: int = 3) -> float:
    """Scorer only: % of placed requests whose staff option is among the k highest-scored options."""
    hits = []
    for rid, t in true.items():
        if t == "REJECT":
            continue
        g = scores[scores["request_id"] == rid].sort_values("score", ascending=False)
        hits.append(int(t in set(g["option_id"].head(k))))
    return float(np.mean(hits) * 100) if hits else float("nan")


def resolution_rate(pred: pd.Series, violations: pd.Series, unchecked=None) -> np.ndarray:
    """1 per request if it got a non-reject option that caused no violation."""
    v = violations.reindex(pred.index)
    known = True if unchecked is None else unchecked.reindex(pred.index).eq(0)
    return ((pred != "REJECT") & v.eq(0) & known).astype(int).to_numpy()


def violations(
    chosen: pd.DataFrame, free: pd.Series | None, max_added: int, rules=None,
    *, rooms: dict | None = None
) -> dict:
    """Independent checker on the final assignment.

    V_acad comes from the feasibility rules engine (SCRUM-50) when `rules` is given: either a
    `feasibility.tables.Checker` or any callable (request_id, option_id) -> list[RuleResult].
    Without it V_acad stays None, as before. `V_acad_unchecked` counts chosen options whose
    academic rules could not run for missing data, so a 0 is never overstated.
    rooms: optional {(crn, ...): free seats}; students over a shared room's seats count in V_cap.
    """
    ch = chosen[chosen["chosen"] == 1]
    timing = pd.to_numeric(ch["clash_minutes"], errors="coerce")
    unknown_time = ~np.isfinite(timing) | timing.lt(0) | ch.option_id.eq("NEW")
    clash = timing.gt(0) & ~unknown_time
    v_time = int(clash.sum())
    v_cap = 0
    per_req = pd.Series(0, index=chosen["request_id"].unique())
    per_req_unchecked = per_req.copy()
    per_req_unchecked.loc[ch.loc[unknown_time, "request_id"]] += 1
    per_req.loc[ch.loc[clash, "request_id"]] += 1
    if free is not None:
        crn = pd.to_numeric(ch["option_id"], errors="coerce")
        load = crn.value_counts()
        over = (load - (free.reindex(load.index).fillna(0) + max_added)).clip(lower=0)
        v_cap = int(over.sum())
        bad = set(over[over > 0].index)
        for group, seats in (rooms or {}).items():
            extra = max(int(load.reindex(list(group)).fillna(0).sum() - seats), 0)
            if extra:
                v_cap += extra
                bad |= set(group)
        per_req.loc[ch.loc[crn.isin(bad), "request_id"]] += 1
    v_acad = unchecked = None
    if rules is not None:
        from .feasibility import ACADEMIC_RULES
        from .feasibility import violations as academic

        run = rules.check if hasattr(rules, "check") else rules
        v_acad = unchecked = 0
        for rid, oid in ch[["request_id", "option_id"]].itertuples(index=False):
            if str(oid) == "REJECT":
                continue
            results = run(rid, oid)
            if academic(results):
                v_acad += 1
                per_req.loc[rid] += 1
            elif any(r.rule in ACADEMIC_RULES and r.unchecked for r in results):
                unchecked += 1
    return {
        "V_acad": v_acad,
        "V_acad_unchecked": unchecked,
        "V_time": v_time,
        "V_time_unchecked": int(unknown_time.sum()),
        "V_cap": v_cap,
        "per_request": per_req,
        "per_request_unchecked": per_req_unchecked,
    }


def paired_bootstrap(a: np.ndarray, b: np.ndarray, n: int = 1000, seed: int = 0) -> dict:
    """Difference mean(b) - mean(a) in percentage points with a 95% percentile interval."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    idx = rng.integers(0, len(a), size=(n, len(a)))
    d = (b[idx].mean(1) - a[idx].mean(1)) * 100
    return {
        "diff": float((b.mean() - a.mean()) * 100),
        "lo": float(np.percentile(d, 2.5)),
        "hi": float(np.percentile(d, 97.5)),
    }


def mcnemar(a: np.ndarray, b: np.ndarray) -> dict:
    """Exact McNemar test on paired 0/1 outcomes (a = baseline, b = model)."""
    a, b = np.asarray(a), np.asarray(b)
    only_b, only_a = int(((b == 1) & (a == 0)).sum()), int(((a == 1) & (b == 0)).sum())
    p = binomtest(only_b, only_a + only_b, 0.5).pvalue if only_a + only_b else 1.0
    return {"model_only": only_b, "baseline_only": only_a, "p_value": float(p)}


def win_rule(res_ci: dict, agr_ci: dict, v_model: int) -> bool:
    """Spec win rule: both differences >= 0, at least one interval entirely above 0, zero violations."""
    return (
        res_ci["diff"] >= 0
        and agr_ci["diff"] >= 0
        and (res_ci["lo"] > 0 or agr_ci["lo"] > 0)
        and v_model == 0
    )


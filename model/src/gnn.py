"""Synthetic stage of the GNN (Stage 2 protocol): pretraining and the planted-rule check.

    python -m src.gnn suite                        # 13-term suite: learning curve + pretraining
    python -m src.gnn synthetic                    # small set, planted relational rule
    python -m src.gnn synthetic --labels original  # small set, the generator's own labels

Every model gets the same inputs: the 43 columns of the best gradient-boosting run (transfer
features + catalogue rules), computed for the synthetic rows by the harness itself
(capsis_model.features.build_features). The GNN (capsis_model.gnn) adds only the structure.

  * planted labels depend on OTHER students' requests (demand per section), which no option row
    shows; the GNN should recover the rule and carry it to a new term.
  * the trained GNN is saved for fine-tuning on the real training terms (--gnn in the harness).

Experimenting here is allowed by the protocol; it never touches real data.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from capsis_model.features import BOOLEAN, build_features, feature_set
from capsis_model.gnn import GNNScorer, student_split
from capsis_model.scorers import GBScorer
from src import config, data

FEATURES, GRAPH = feature_set("transfer", catalogue=True)  # the E4 inputs
NO_GRAPH = [f for f in FEATURES if f not in GRAPH]


# ---- planted relational rule --------------------------------------------------------------------
def planted_labels(options: pd.DataFrame, threshold: float | None = None) -> tuple[pd.DataFrame, float]:
    """Relabel synthetic options with a rule that depends on other students' requests.

    demand(s) = requests in the same term asking for section s; load = demand / capacity.
      requested section clash-free and (student is a senior, or its load <= T) -> requested
      else the least-loaded other clash-free section with load <= T            -> alternative
      else                                                                      -> new section
    T is the 60th percentile of load over requested sections of the training split, and the
    same T is reused for any other split, so the rule is identical everywhere. The synthetic
    demand columns are unrelated to this demand, so no option row reveals it.
    """
    o = options.copy()
    is_new = o.candidate_crn.astype(str).eq(data.NEW)
    asked = o[(o.is_requested_section == 1) & ~is_new]
    demand = asked.groupby(["term_code", "candidate_crn"]).size()
    key = list(zip(o.term_code, o.candidate_crn, strict=True))
    o["_load"] = demand.reindex(key).fillna(0).to_numpy() / o.capacity.clip(lower=1)
    if threshold is None:
        threshold = float(o.loc[(o.is_requested_section == 1) & ~is_new, "_load"].quantile(0.6))

    o["label"] = 0
    for _, g in o.groupby("request_id", sort=False):
        sec = g[~g.candidate_crn.astype(str).eq(data.NEW)]
        req = sec[sec.is_requested_section == 1].iloc[0]
        free = sec[(sec.clash_minutes == 0) & (sec._load <= threshold)]
        if req.clash_minutes == 0 and (req.class_level == 4 or req._load <= threshold):
            pick = req.name
        elif len(alt := free[free.index != req.name]):
            pick = alt._load.idxmin()
        else:
            pick = g.index[g.candidate_crn.astype(str).eq(data.NEW)][0]
        o.loc[pick, "label"] = 1
    return o.drop(columns="_load"), threshold


# ---- synthetic rows in the harness's format -------------------------------------------------------
def synthetic_frame(split: str, labels: str, threshold: float | None = None):
    """Synthetic options with the harness's 43 feature columns. Synthetic codes are mapped to the
    real ones where they differ (major EE -> ECE, error prerequisite -> prereq)."""
    o = data.load_synthetic_training(split).options.copy()
    o = o.astype({c: str for c in o.columns if isinstance(o[c].dtype, pd.CategoricalDtype)})
    if labels == "planted":
        o, threshold = planted_labels(o, threshold)
    o["major"] = o["major"].replace({"EE": "ECE"})
    o["error_type"] = o["error_type"].replace({"prerequisite": "prereq"})
    o["option_id"] = o["candidate_crn"].astype(str)
    days = np.array(list("MTWRF"))
    flags = o[[f"day_{d}" for d in "MTWRF"]].to_numpy(dtype=bool)
    o["days"] = ["".join(days[f]) or np.nan for f in flags]
    for c in BOOLEAN:
        o[c] = o[c].astype(int).astype(bool)
    requests = o.drop_duplicates("request_id")[["term_code", "request_id", "student", "course",
                                                 "hours_since_form_open"]]
    return build_features(o, requests), threshold


def ranking(scores: np.ndarray, frame: pd.DataFrame) -> dict:
    """Exact (staff's option ranked first) and top-3, overall and by staff outcome, in %."""
    o = frame.assign(_s=scores)
    o["_rank"] = o.groupby("request_id")["_s"].rank(ascending=False, method="first")
    pos = o[o.label == 1]
    new = pos.option_id.astype(str).eq(data.NEW)
    kind = np.where(new, "new_section", np.where(pos.is_requested_section == 1, "requested", "alternative"))
    out = {"exact": float((pos._rank == 1).mean() * 100), "top3": float((pos._rank <= 3).mean() * 100)}
    for k in ("requested", "alternative", "new_section"):
        sel = kind == k
        out[k] = float((pos._rank[sel] == 1).mean() * 100) if sel.any() else float("nan")
        out[f"n_{k}"] = int(sel.sum())
    return out


def _report(title: str, res: dict) -> None:
    names = list(res)
    rows = [("Exact: staff's option ranked first", "exact"), ("Staff's option in top 3", "top3"),
            ("  requested section", "requested"), ("  alternative section", "alternative"),
            ("  new section", "new_section")]
    first = res[names[0]]
    print(f"\n{title:50s}" + "".join(f"{n:>17s}" for n in names))
    for label, k in rows:
        n = f" (n={first[f'n_{k}']})" if f"n_{k}" in first else ""
        print(f"{(label + n):50s}" + "".join(f"{res[m][k]:17.1f}" for m in names))


def run_synthetic(labels: str, out_dir: Path) -> dict:
    """Two evaluations, like the real ones: held-out students inside the training terms (as the
    real cross-fit) and a separate synthetic term of unseen students (as the forward fold)."""
    tr, threshold = synthetic_frame("train", labels)
    te, _ = synthetic_frame("validation", labels, threshold)
    held = student_split(tr, 0.2, config.SEED)
    test_rows = tr.request_id.map(held)
    fit, held_out = tr[~test_rows], tr[test_rows]
    print(f"Synthetic {labels} labels, {len(FEATURES)} input columns for every model: "
          f"{fit.request_id.nunique()} training requests, {held_out.request_id.nunique()} held-out "
          f"students' requests, {te.request_id.nunique()} requests in a separate term")

    models = {
        "Plain GB": GBScorer(features=NO_GRAPH, seed=config.SEED),
        "GB + graph": GBScorer(features=FEATURES, seed=config.SEED),
        "GNN": GNNScorer(FEATURES, seed=config.SEED, log=print),
    }
    res_in, res_new = {}, {}
    for name, m in models.items():
        print(f"training {name} ...")
        m.fit(fit)
        res_in[name] = ranking(m.score(held_out), held_out)
        res_new[name] = ranking(m.score(te), te)
    _report("Held-out students, same terms (like cross-fit), %", res_in)
    _report("Separate term, unseen students (like forward), %", res_new)

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"synthetic_{labels}_pretrained.pt"
    models["GNN"].save(path)
    print(f"\nsaved the trained GNN for fine-tuning: {path}")
    return {"held_out": res_in, "new_term": res_new}


# ---- 13-term synthetic suite (src.synthetic_terms): learning curve and pretraining ---------------
SUITE = config.SYNTHETIC_DIR / "terms"
CURVE = (1, 2, 5, 10)  # pretraining terms used


def load_suite(path: Path = SUITE):
    """The suite's option rows with the harness's 43 features (features.csv) and its synthetic
    registrations at form opening. Generate first: python -m src.synthetic_terms --out <path>."""
    from capsis_model.features import CATEGORICAL

    f = pd.read_csv(path / "features.csv", keep_default_na=False, low_memory=False)
    for c in [*FEATURES, "label", "is_requested_section"]:
        if c not in CATEGORICAL:
            f[c] = pd.to_numeric(f[c], errors="coerce")
    reg = pd.read_csv(path / "enrollments.csv")
    return f, reg


def run_suite(out_dir: Path, sizes=CURVE) -> dict:
    """Train on the first k pretraining terms (k in `sizes`) and evaluate on the three separate
    evaluation terms; all models read the same 43 columns. "GNN + schedules" also sees students'
    registered sections, which exist only in synthetic data (real request-time schedules are not
    available), so it measures what such data would be worth; it is never used on real data."""
    from src.synthetic_terms import EVALUATION_TERMS, TRAIN_TERMS

    f, reg = load_suite()
    ev = f[f.term_code.isin(EVALUATION_TERMS)]
    print(f"Synthetic suite: {f.request_id.nunique()} requests, {len(TRAIN_TERMS)} pretraining terms, "
          f"evaluation on {len(EVALUATION_TERMS)} separate terms ({ev.request_id.nunique()} requests); "
          f"{len(FEATURES)} input columns for every model")
    curve = {}
    for k in sizes:
        tr = f[f.term_code.isin(TRAIN_TERMS[:k])]
        models = {
            "Plain GB": GBScorer(features=NO_GRAPH, seed=config.SEED),
            "GB + graph": GBScorer(features=FEATURES, seed=config.SEED),
            "GNN": GNNScorer(FEATURES, seed=config.SEED),
            "GNN + schedules": GNNScorer(FEATURES, seed=config.SEED, registrations=reg),
        }
        res = {}
        for name, m in models.items():
            print(f"  {k} term(s), {tr.request_id.nunique()} requests: training {name} ...", flush=True)
            m.fit(tr)
            res[name] = ranking(m.score(ev), ev)
        curve[k] = res
        _report(f"Trained on {k} term(s) ({tr.request_id.nunique()} requests), %", res)
        if k == max(sizes):
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / "synthetic_suite_pretrained.pt"
            models["GNN"].save(path)  # same graph structure as the real data: no schedules
            print(f"\nsaved the pretrained GNN for fine-tuning on real data: {path}")
    print("\nLearning curve, exact (staff's option ranked first), separate evaluation terms, %")
    names = list(curve[sizes[0]])
    print(f"{'terms':>6s} {'requests':>9s}" + "".join(f"{n:>17s}" for n in names))
    for k in sizes:
        n_req = f[f.term_code.isin(TRAIN_TERMS[:k])].request_id.nunique()
        print(f"{k:6d} {n_req:9d}" + "".join(f"{curve[k][n]['exact']:17.1f}" for n in names))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "synthetic_suite_curve.json").write_text(json.dumps(curve, indent=1), encoding="utf-8")
    return curve


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="python -m src.gnn")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("synthetic", help="train and evaluate on synthetic data, save the GNN")
    s.add_argument("--labels", choices=["planted", "original"], default="planted",
                   help="planted: relational rule the GNN should recover; original: the generator's labels")
    s.add_argument("--out", default=str(config.OUTPUT_DIR / "gnn"))
    u = sub.add_parser("suite", help="learning curve on the 13-term suite; saves the pretrained GNN")
    u.add_argument("--out", default=str(config.OUTPUT_DIR / "gnn"))
    u.add_argument("--sizes", default=",".join(map(str, CURVE)),
                   help="numbers of pretraining terms, comma-separated (default 1,2,5,10)")
    a = p.parse_args()
    if a.cmd == "suite":
        run_suite(Path(a.out), tuple(int(x) for x in a.sizes.split(",")))
    else:
        run_synthetic(a.labels, Path(a.out))

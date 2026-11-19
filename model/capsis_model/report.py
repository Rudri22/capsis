"""Write results/report.md and the charts from metrics.json / predictions.csv. Aggregates only, no student data."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .data import TERM_NAMES

# Reference palette (dataviz skill): categorical slots 1-3, validated all-pairs; text in ink tokens.
SERIES = {"rule_baseline": "#8a8984", "gb_no_graph": "#2a78d6", "gb_graph": "#eb6834"}
LABEL = {
    "rule_baseline": "Rule baseline",
    "gb_no_graph": "Gradient boosting",
    "gb_graph": "Gradient boosting + graph features",
}
INK, INK2, GRID, SURFACE = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
CLASSES = ["placed_requested", "placed_alternative", "placed_new_section", "rejected"]
CLASS_LABEL = {
    "placed_requested": "Requested section",
    "placed_alternative": "Other section",
    "placed_new_section": "New section",
    "rejected": "Rejected",
}


def _style(ax):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _bars(ax, groups, series, values, ylabel):
    n = len(series)
    w = 0.8 / n
    x = np.arange(len(groups))
    for i, s in enumerate(series):
        v = values[s]
        b = ax.bar(
            x + (i - (n - 1) / 2) * w, v, w - 0.03, color=SERIES[s], label=LABEL[s], zorder=2
        )
        for rect, val in zip(b, v, strict=False):
            if not np.isnan(val):
                ax.text(
                    rect.get_x() + rect.get_width() / 2,
                    val + 1,
                    f"{val:.0f}",
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=INK2,
                )
    ax.set_xticks(x, groups)
    ax.set_ylim(0, 105)
    ax.set_ylabel(ylabel, color=INK2, fontsize=9)
    _style(ax)


def charts(res: dict, preds: pd.DataFrame | None, out: Path) -> list[str]:
    files = []
    folds = res["folds"]
    scorers = list(folds[0]["scorers"].keys())
    groups = [f["kind"].replace("dev-", "") for f in folds]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), facecolor=SURFACE)
    for ax, key, title in [
        (axes[0], "scorer_agreement_placed", "Picks staff's exact section (%)"),
        (axes[1], "top3_placed", "Staff's section in top 3 (%)"),
    ]:
        vals = {s: [f["scorers"][s][key] for f in folds] for s in scorers}
        _bars(ax, groups, scorers, vals, "% of placed requests")
        ax.set_title(title, color=INK, fontsize=11, loc="left")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left", labelcolor=INK2)
    fig.tight_layout()
    fig.savefig(out / "agreement_by_fold.png", dpi=150)
    plt.close(fig)
    files.append("agreement_by_fold.png")

    cf = next((f for f in folds if f["kind"] == "dev-crossfit"), None)
    if cf and "per_class" in cf["scorers"][scorers[0]]:
        fig, ax = plt.subplots(figsize=(9, 3.6), facecolor=SURFACE)
        vals = {s: [cf["scorers"][s]["per_class"][c] for c in CLASSES] for s in scorers}
        _bars(ax, [CLASS_LABEL[c] for c in CLASSES], scorers, vals, "% matching staff")
        ax.set_title(
            "Agreement by staff outcome, after the optimizer (cross-fit, Fall 2025-26)",
            color=INK,
            fontsize=11,
            loc="left",
        )
        ax.legend(frameon=False, fontsize=8, loc="upper right", labelcolor=INK2)
        fig.tight_layout()
        fig.savefig(out / "per_class_agreement.png", dpi=150)
        plt.close(fig)
        files.append("per_class_agreement.png")

    if preds is not None and len(preds):
        p = preds[(preds["fold"].str.startswith("dev-crossfit")) & (preds["scorer"] == "gb_graph")]
        if len(p):
            pc = p
            m = pd.crosstab(pc["true_class"], pc["pred_class"]).reindex(
                index=CLASSES, columns=CLASSES, fill_value=0
            )
            share = m.div(m.sum(1).replace(0, np.nan), axis=0) * 100
            fig, ax = plt.subplots(figsize=(6.2, 4.6), facecolor=SURFACE)
            ax.imshow(
                share.fillna(0).to_numpy(),
                cmap=matplotlib.colors.LinearSegmentedColormap.from_list(
                    "seq", ["#f2f6fc", "#2a78d6", "#0d3a75"]
                ),
                vmin=0,
                vmax=100,
            )
            for i in range(4):
                for j in range(4):
                    v, n = share.iat[i, j], m.iat[i, j]
                    ax.text(
                        j,
                        i,
                        "–" if np.isnan(v) else f"{v:.0f}%\n(n={n})",
                        ha="center",
                        va="center",
                        fontsize=8,
                        color="white" if (not np.isnan(v) and v > 55) else INK,
                    )
            ax.set_xticks(range(4), [CLASS_LABEL[c] for c in CLASSES], fontsize=8, color=INK2)
            ax.set_yticks(range(4), [CLASS_LABEL[c] for c in CLASSES], fontsize=8, color=INK2)
            ax.set_xlabel("Model + optimizer decided", color=INK2, fontsize=9)
            ax.set_ylabel("Staff decided", color=INK2, fontsize=9)
            ax.set_title(
                "Where the model's decisions land (row %)", color=INK, fontsize=11, loc="left"
            )
            for s in ax.spines.values():
                s.set_visible(False)
            fig.tight_layout()
            fig.savefig(out / "confusion_gb_graph.png", dpi=150)
            plt.close(fig)
            files.append("confusion_gb_graph.png")

    imp = res.get("feature_importance")
    if imp:
        s = pd.Series(imp).sort_values().tail(15)
        fig, ax = plt.subplots(figsize=(7, 4.6), facecolor=SURFACE)
        ax.barh(s.index, s.values, color=SERIES["gb_graph"], height=0.6, zorder=2)
        ax.xaxis.grid(True, color=GRID)
        ax.yaxis.grid(False)
        _style(ax)
        ax.yaxis.grid(False)
        ax.set_xlabel(
            "Drop in exact-section agreement when shuffled (points)", color=INK2, fontsize=9
        )
        ax.set_title(
            "Which features the model relies on (dev-forward)", color=INK, fontsize=11, loc="left"
        )
        fig.tight_layout()
        fig.savefig(out / "feature_importance.png", dpi=150)
        plt.close(fig)
        files.append("feature_importance.png")
    return files


def _fmt(v, d=1):
    return "–" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{d}f}"


def write_report(out_dir: str) -> Path:
    out = Path(out_dir)
    res = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    preds = pd.read_csv(out / "predictions.csv") if (out / "predictions.csv").exists() else None
    files = charts(res, preds, out)
    L = [
        "# CAP-SIS model evaluation",
        "",
        "Generated by `python -m capsis_model evaluate`. Aggregates only; no student identifiers.",
        "",
        "Historical reconstruction experiment. Unknown timing and advisory NEW selections are "
        "reported as unchecked and excluded from timing-checked resolution; zero observed "
        "conflicts does not certify overall feasibility.",
        "",
    ]
    for fold in res.get("folds", []):
        for name, scorer in fold.get("scorers", {}).items():
            L.append(f"- {fold.get('name', 'fold')} / {name}: "
                     f"{scorer.get('V_time_unchecked', 'not recorded')} timing checks unresolved.")
    L.append("")
    cfg = res["config"]
    L += [
        f"Optimizer: max {cfg['max_added_seats']} added seats per section"
        f"{', shared-room seats respected' if cfg.get('room_limits') else ''}, seat cost {cfg['seat_cost']}, "
        f"{'rules baseline uses the catalogue rules, ' if cfg.get('baseline_catalogue') else ''}"
        f"feature set: {cfg.get('feature_set', 'full')}"
        f"{' + catalogue rules' if cfg.get('catalogue_features') else ''}, "
        f"new-section budget: {cfg.get('new_sections', 'none')}, "
        f"{'department policy, lean ' + str(cfg.get('policy_lean')) + ' (actions.csv), ' if cfg.get('policy') else ''}"
        f"new-section cost {cfg['new_section_cost']}, clashes forbidden: {cfg['forbid_clash']}. "
        f"Training weights: {cfg['weighting']}."
        f"{' Request-time schedules: two columns for GB + graph features; clashes recomputed from them.' if cfg.get('schedules') else ''}"
        f"{' Department data: seats at form opening, earlier overrides, form fields and last term totals for every learned model.' if cfg.get('department') else ''}"
        f"{' Sections staff opened after the form are removed from the options.' if cfg.get('opened_sections_removed') else ' Sections staff opened after the form are kept as options (leaks the new-section decision).' if cfg.get('opened_sections_removed') is False else ''}",
        "",
    ]
    for f in res["folds"]:
        L += [
            f"## {f['name']}",
            "",
            f"Train requests: {f['n_train_requests']} · evaluated requests: {f['n_eval_requests']} · "
            f"staff outcomes: {', '.join(f'{k} {v}' for k, v in f['true_class_counts'].items())} · "
            f"staff section listed among options: {_fmt(f['option_coverage'])}% · staff resolution "
            f"{_fmt(f['staff_resolution'])}%, staff placements with a timetable clash: {f['staff_V_time']}",
            "",
            "| Scorer | Exact section (scorer) | Top-3 | Agreement after optimizer | Resolution | Macro | Reject recall | V_time | V_cap | Seats added | New sections |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for s, v in f["scorers"].items():
            L.append(
                f"| {LABEL.get(s, s)} | {_fmt(v['scorer_agreement_placed'])} | {_fmt(v['top3_placed'])} | "
                f"{_fmt(v.get('system_agreement'))} | {_fmt(v.get('resolution_rate'))} | "
                f"{_fmt(v.get('per_class', {}).get('macro'))} | {_fmt(v.get('reject_recall'))} | "
                f"{v.get('V_time', '–')} | {v.get('V_cap', '–')} | {v.get('seats_added', '–')} | {v.get('new_sections', '–')} |"
            )
        for s, v in f["scorers"].items():
            if "vs_baseline" in v:
                vb = v["vs_baseline"]
                verdict = ("pending unresolved timing" if vb["wins"] is None
                           else "wins" if vb["wins"] else "does not win")
                L.append(
                    f"- **{LABEL.get(s, s)} vs baseline** (after optimizer): agreement {vb['agreement']['diff']:+.1f} pts "
                    f"[95% CI {vb['agreement']['lo']:+.1f}, {vb['agreement']['hi']:+.1f}], resolution "
                    f"{vb['resolution']['diff']:+.1f} pts, McNemar p = {vb['mcnemar']['p_value']:.3f} → "
                    f"**{verdict}** under the spec's rule."
                )
        if any("policy_actions" in v for v in f["scorers"].values()):
            kinds = [
                "requested",
                "alternative",
                "schedule_change",
                "other_course",
                "new_section",
                "reject_ineligible",
                "reject_no_fit",
            ]
            L += [
                "",
                "Department policy decisions (number of requests):",
                "",
                "| Scorer | "
                + " | ".join(k.replace("_", " ") for k in kinds)
                + " | of which placed with an override |",
                "|---|" + "---|" * (len(kinds) + 1),
            ]
            for s, v in f["scorers"].items():
                pa = v.get("policy_actions", {})
                counts = [pa.get(k, 0) + pa.get(f"{k}_override", 0) for k in kinds]
                overrides = sum(n for k, n in pa.items() if k.endswith("_override"))
                L.append(
                    f"| {LABEL.get(s, s)} | " + " | ".join(map(str, counts)) + f" | {overrides} |"
                )
            L.append("")
        if any("system_terms" in v for v in f["scorers"].values()):
            st = next(v["system_terms"] for v in f["scorers"].values() if "system_terms" in v)
            L.append(
                f"- System-level metrics use term(s) {', '.join(TERM_NAMES.get(t, str(t)) for t in st)} "
                "(the only evaluated term(s) with section enrollment to reconstruct free seats)."
            )
        L.append("")
    L += ["## Charts", ""] + [f"![{x}]({x})" for x in files] + [""]
    p = out / "report.md"
    # the report uses non-ASCII (->); Windows defaults to cp1252
    p.write_text("\n".join(L), encoding="utf-8")
    return p

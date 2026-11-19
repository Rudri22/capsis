"""Audit saved full-feature tree predictions; never refit or certify old input lineage."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from .data import DEV_TERMS
from .data_audit import SOURCES
from .staff_review import checked_manifest, digest, prepare_review, write_workbook
from .trees import DECISIONS


def historical_cohort(saved, requests, decisions):
    """Keep the original crossfit targets distinct from today's source outcomes."""
    selected = saved.loc[saved.fold.eq("dev-crossfit")].copy()
    if selected.empty or not selected.request_id.is_unique:
        raise ValueError("Need unique saved dev-crossfit predictions")
    if not selected.term_code.isin(DEV_TERMS).all():
        raise ValueError("Historical audit must contain development terms only")
    for col in ["decision", "tree", "forest"]:
        if not selected[col].isin(DECISIONS.values()).all():
            raise ValueError("Unknown saved action")
    req, dec = requests.set_index("request_id"), decisions.set_index("request_id")
    if not req.index.is_unique or not dec.index.is_unique:
        raise ValueError("Current source identities must be unique")
    if (
        not selected.request_id.isin(req.index).all()
        or not selected.request_id.isin(dec.index).all()
    ):
        raise ValueError("Saved predictions contain unlinked source requests")
    selected = selected.set_index("request_id")
    rows = req.loc[selected.index]
    if not pd.to_numeric(rows.term_code).eq(selected.term_code).all():
        raise ValueError("Saved term disagrees with the current request identity")
    form = rows[["term_code", "student", "course", "major", "class_raw", "error_type"]].copy()
    form["term_code"] = pd.to_numeric(form.term_code).astype(int)
    form["decision"] = selected.decision
    # These are today's source uncertainty flags, not independently recovered
    # training-time flags. The workbook and summary make the distinction explicit.
    form["label_flagged"] = dec.loc[form.index].label_source.eq("schedule") | dec.loc[
        form.index
    ].section_from.eq("assumed_requested")
    selected["student"] = form.student
    selected["course"] = form.course
    selected["evaluation"] = "student-crossfit"
    selected["fold"] = "individual_fold_not_retained_in_saved_csv"
    selected["tree_rule"] = (
        "Saved out-of-fold path unavailable; all-development refit rules are not this prediction's explanation"
    )
    selected["training_leaf_support"] = np.nan
    return form, selected.reset_index()


def run_historical_review(
    clean, schedules, resis, evidence_dir, saved_run, out, *, term=202620, controls=20, seed=0
):
    """Freeze existing artifacts and prepare a tree-primary retrospective audit."""
    if term not in DEV_TERMS:
        raise ValueError("Select a development term")
    roots = {"clean": Path(clean), "schedules": Path(schedules), "resis": Path(resis)}
    original, destination = Path(saved_run), Path(out)
    if destination.exists() or any(
        destination.resolve() == p.resolve() or p.resolve() in destination.resolve().parents
        for p in [*roots.values(), original, Path(evidence_dir)]
    ):
        raise ValueError("Use a fresh output outside all original sources")
    _, expected = checked_manifest(evidence_dir)
    source_paths = {
        name: roots[group] / filename
        for group, names in SOURCES.items()
        for name, filename in names.items()
    }
    originals = {
        name: original / name
        for name in ["predictions.csv", "results.json", "report.md", "tree_rules.txt"]
    }
    before = {name: digest(path) for name, path in source_paths.items()}
    snapshots = {name: digest(path) for name, path in originals.items()}
    code = {
        p.name: digest(p) for p in [Path(__file__), Path(__file__).with_name("staff_review.py")]
    }
    if before != expected:
        raise ValueError("Current evidence sources changed since the completed audit")
    saved_result = json.loads(originals["results.json"].read_text(encoding="utf-8"))
    if not saved_result["config"].get("schedules") or not saved_result["config"].get("department"):
        raise ValueError("Expected the saved full-feature schedule/department study")
    saved = pd.read_csv(originals["predictions.csv"])

    def read(folder, name):
        return pd.read_csv(Path(folder) / name, dtype=str, keep_default_na=False)

    req, dec = read(clean, "requests.csv"), read(clean, "decisions.csv")
    form, predictions = historical_cohort(saved, req, dec)
    tables, summary = prepare_review(
        form,
        predictions,
        req,
        dec,
        read(evidence_dir, "request_evidence.csv"),
        read(evidence_dir, "option_evidence.csv"),
        read(evidence_dir, "section_inventory.csv"),
        term=term,
        controls=controls,
        seed=seed,
        primary_models=("tree",),
        target_policy="saved_snapshot",
        case_prefix="F",
    )
    full = tables["Full_comparison"]
    full.rename(columns={"label_flagged": "current_source_label_flagged"}, inplace=True)
    full["saved_out_of_fold_path_available"] = False
    full["original_training_input_lineage_verified"] = False
    tables["Target_versions"] = full.loc[
        full.saved_target_differs_from_current_source,
        [
            "case_id",
            "term_code",
            "course",
            "saved_evaluation_target",
            "current_source_department_action",
            "current_source_outcome_raw",
            "crossfit_tree_intention",
            "current_source_label_flagged",
            "staff_reason_code",
            "staff_reason_evidence_reference",
            "review_status",
        ],
    ].copy()
    current = dec.set_index("request_id").outcome.map(DECISIONS).reindex(form.index)
    diffs = form.decision.ne(current)
    summary.update(
        {
            "primary_model": "Original full-feature decision tree; saved post_review_75_76 dev-crossfit predictions",
            "baseline_role": "Restricted-model packet is a separate comparison, not the primary audit",
            "original_development_requests": len(form),
            "original_tree_crossfit_accuracy": float(
                100 * predictions.tree.eq(predictions.decision).mean()
            ),
            "original_feature_count": len(saved_result["config"]["inputs"]),
            "original_config": saved_result["config"],
            "all_terms_saved_target_current_source_differences": int(diffs.sum()),
            "target_version_differences_by_term": {
                str(int(t)): int(diffs.loc[g.index].sum()) for t, g in form.groupby("term_code")
            },
            "original_training_input_manifest_available": False,
            "original_individual_fold_membership_available": False,
            "saved_per_case_out_of_fold_paths_available": False,
            "no_retraining_performed": True,
            "current_source_label_flagged": summary.pop("label_flagged"),
            "selection_reason": "Same latest development semester as the restricted packet; audit triage uses the primary full-feature tree and explicit label-version discrepancies",
        }
    )
    summary["limitations"] += [
        "The old run has no input-hash manifest; current records are lookup/evidence sources, not certified copies of original training inputs",
        "Saved targets differ from current source actions for some requests; both versions are preserved without deciding which is correct",
        "Individual folds and per-case fitted trees were not retained; paths from the final all-development tree are not used as out-of-fold explanations",
        "No original feature reconstruction or new fit was performed; this packet cannot certify leakage-free or deployable performance",
    ]

    def unchanged():
        return (
            before == {name: digest(p) for name, p in source_paths.items()}
            and snapshots == {name: digest(p) for name, p in originals.items()}
            and code == {name: digest(Path(__file__).with_name(name)) for name in code}
        )

    if not unchanged():
        raise ValueError("Sources or preparation code changed")
    destination.mkdir(parents=True)
    snapshot_dir = destination / "saved_original"
    snapshot_dir.mkdir()
    for name, path in originals.items():
        shutil.copyfile(path, snapshot_dir / name)
    for name, frame in tables.items():
        frame.to_csv(destination / (name + ".csv"), index=False)
    write_workbook(tables, summary, destination / f"CAPSIS_Main_Tree_Staff_Audit_{term}.xlsx")
    (destination / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    if not unchanged():
        raise ValueError("Sources changed while writing; packet remains incomplete")
    manifest = {
        "source_sha256_before": before,
        "source_sha256_after": before,
        "saved_original_sha256_before": snapshots,
        "saved_original_sha256_after": snapshots,
        "original_training_input_manifest": "not_available_not_reconstructed",
        "preparation_code_sha256": code,
        "outputs_sha256": {
            p.relative_to(destination).as_posix(): digest(p)
            for p in destination.rglob("*")
            if p.is_file()
        },
        "status": "retrospective primary-model audit prepared; staff adjudication and feasibility pending",
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return summary

"""Frozen, paired retrospective full-tree checklist study; no final-term scoring."""

import argparse
import importlib.metadata
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.metrics import accuracy_score
from sklearn.tree import DecisionTreeClassifier, export_text

from . import cleaning, trees
from .checklist_inputs import (
    EXTRA_FIELDS,
    active_columns,
    attach_master_claims,
    evidence_template,
    merge_verified_evidence,
    sha256,
)
from .data import DEV_TERMS


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def source_hashes(root, original, raw_root, repo):
    paths = set()
    for folder in (root / "data/clean", root / "data/resis", root / "data/request_time"):
        paths.update(folder.glob("*.csv"))
    paths.update(original / name for name in ("results.json", "predictions.csv", "report.md"))
    paths.update(Path(raw_root).glob("Fall 2025-2026 registration*.xlsx"))
    paths.update(Path(raw_root).glob("Spring 2025-2026 registration*.xlsx"))
    paths.update(Path(raw_root).glob("Spring 2024-2025 registration*.xlsx"))
    for folder in (repo / "model/capsis_model", repo / "pipeline/capsis_data"):
        paths.update(folder.glob("*.py"))
    paths.update(p for p in (repo / "model/rules").iterdir() if p.is_file())
    paths.add(repo / "model/reports/checklist_retraining_20261120/protocol.md")
    catalogue_protocol = repo / "model/reports/catalogue_dependency_20261120/protocol.md"
    if catalogue_protocol.exists():
        paths.add(catalogue_protocol)
    if cleaning.PROGRAMS_FILE.exists():
        paths.add(cleaning.PROGRAMS_FILE)
    return {str(p.resolve()): sha256(p) for p in sorted(paths)}


def assert_hashes(expected):
    if any(not Path(p).is_file() or sha256(p) != value for p, value in expected.items()):
        raise ValueError("Frozen source/code changed: prepare a new, separately identified run")


def freeze_cohort(table, saved):
    saved = saved.loc[saved.fold.eq("dev-crossfit")].set_index("request_id")
    if not saved.index.is_unique or not table.index.is_unique:
        raise ValueError("Duplicate original or reconstructed request IDs")
    if set(table.index) != set(saved.index):
        raise ValueError("Reconstruction does not match the original frozen development cohort")
    table = table.loc[saved.index].copy()
    if not table.decision.equals(saved.decision):
        raise ValueError(
            "Reconstruction changed original targets; reconcile without overwriting them"
        )
    if not table.term_code.isin(DEV_TERMS).all() or table.student.isna().any():
        raise ValueError("Only recorded development students are allowed")
    return table


def prepare(root, original, raw_root, out, repo, evidence=None):
    out.mkdir(parents=True, exist_ok=False)
    before = source_hashes(root, original, raw_root, repo)
    if evidence:
        before[str(Path(evidence).resolve())] = sha256(evidence)
    frame, decisions = trees.load_frame(
        str(root / "data/clean"),
        str(root / "data/resis"),
        str(root / "data/request_time"),
        department=True,
        terms=list(DEV_TERMS),
    )
    table = freeze_cohort(
        trees.request_table(frame, decisions), pd.read_csv(original / "predictions.csv")
    )
    baseline = json.loads((original / "results.json").read_text())["config"]["inputs"]
    if len(baseline) != 34 or any(c not in table or table[c].isna().all() for c in baseline):
        raise ValueError("The original full34 baseline cannot be reconstructed")
    records = pd.read_csv(evidence) if evidence else None
    table, verification = merge_verified_evidence(table, records)
    requests = pd.read_csv(root / "data/clean/requests.csv")
    table, claims, links = attach_master_claims(table, requests, raw_root)
    assert_hashes(before)
    joblib.dump(table, out / "features.joblib", compress=3)
    links.to_csv(out / "private_claim_links.csv", index=False)
    evidence_template(table).to_csv(out / "checklist_evidence_template.csv", index=False)
    coverage = {
        str(term): {
            c: {
                "positive": int(rows[c].eq(1).sum()),
                "negative": int(rows[c].eq(0).sum()),
                "unknown": int(rows[c].isna().sum()),
            }
            for c in EXTRA_FIELDS
        }
        for term, rows in table.groupby("term_code")
    }
    manifest = {
        "purpose": "retrospective full34 paired development comparison; timing provenance uncertified",
        "development_terms": list(DEV_TERMS),
        "excluded_term": 202710,
        "requests": len(table),
        "students": int(table.student.nunique()),
        "original_targets_changed": 0,
        "baseline": baseline,
        "verification": verification,
        "claims": claims,
        "coverage": coverage,
        "available_extra_fields": active_columns(table, [], True),
        "source_and_code_sha256": before,
        "features_sha256": sha256(out / "features.joblib"),
        "versions": {
            p: importlib.metadata.version(p)
            for p in ("numpy", "pandas", "scikit-learn", "joblib", "openpyxl")
        },
        "fixed_search": {"depths": [2, 3, 4, 5], "leaf": 5, "seed": 0, "bar": 0.7},
    }
    write_json(out / "manifest.json", manifest)
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in (
                    "requests",
                    "students",
                    "verification",
                    "available_extra_fields",
                    "coverage",
                )
            }
        ),
        flush=True,
    )
    return manifest


def choose_depth(train, baseline, augmented, fields=EXTRA_FIELDS):
    splits = trees._groups_folds(train, 5, 0)
    best, score = 2, -1
    for depth in (2, 3, 4, 5):
        truth, pred = [], []
        for a, b in splits:
            inner, val = train.iloc[a], train.iloc[b]
            columns = active_columns(inner, baseline, augmented, fields)
            enc = trees.Encoder().fit(inner, columns)
            model = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, random_state=0)
            model.fit(enc.transform(inner), inner.decision)
            truth.extend(val.decision)
            pred.extend(trees.recommend(model, enc.transform(val), bar=0.7))
        candidate = accuracy_score(truth, pred)
        if candidate > score + 1e-9:
            best, score = depth, candidate
    return best


def forward_partitions(table):
    for term in sorted(table.term_code.unique())[1:]:
        test = table.loc[table.term_code.eq(term)]
        earlier = table.loc[table.term_code.lt(term)]
        train = earlier.loc[~earlier.student.isin(test.student)]
        if set(train.student) & set(test.student):
            raise ValueError("Forward validation student overlap")
        if len(train) and train.student.nunique() >= 2:
            yield str(term), train, test, len(earlier) - len(train)


def fit_partition(train, test, baseline, augmented, destination, fields=EXTRA_FIELDS):
    if set(train.student) & set(test.student):
        raise ValueError("Training and evaluation students overlap")
    depth = choose_depth(train, baseline, augmented, fields)
    columns = active_columns(train, baseline, augmented, fields)
    predictions, fitted = trees.fit_predict(train, test, columns, depth, 5, "none", 0)
    joblib.dump(fitted, destination, compress=3)
    rows = test[["term_code", "student", "decision", "label_flagged"]].copy()
    for name, values in predictions.items():
        rows[name] = values
        if name in fitted:
            model = fitted[name]
            probabilities = model.predict_proba(fitted["encoder"].transform(test))
            for j, label in enumerate(model.classes_):
                rows[f"{name}_p_{label}"] = probabilities[:, j]
    return rows, {
        "depth": depth,
        "columns": columns,
        "train_requests": len(train),
        "test_requests": len(test),
    }


def metrics(rows):
    return {
        name: trees.scores(
            rows.decision,
            rows[name].to_numpy(),
            pd.Series(False, index=rows.index),
            rows.label_flagged,
        )
        for name in ("majority", "tree", "forest", "boosting")
    }


def run(out):
    manifest = json.loads((out / "manifest.json").read_text())
    assert_hashes(manifest["source_and_code_sha256"])
    if sha256(out / "features.joblib") != manifest["features_sha256"]:
        raise ValueError("Prepared feature table changed")
    if (out / "started.json").exists():
        raise ValueError("A prepared study can be fitted once; choose a new output directory")
    write_json(out / "started.json", {"manifest_sha256": sha256(out / "manifest.json")})
    table = joblib.load(out / "features.joblib")  # only our hash-checked local artifact
    if not table.term_code.isin(DEV_TERMS).all():
        raise ValueError("Prepared features contain excluded terms")
    baseline = manifest["baseline"]
    profiles = manifest.get("profiles", ["full34", "checklist"])
    if len(profiles) < 2 or profiles[0] != "full34" or len(set(profiles)) != len(profiles):
        raise ValueError("A paired study needs full34 first and distinct comparison profiles")
    profile_fields = manifest.get("profile_extra_fields", {})
    splits = trees._groups_folds(table, 5, 0)
    write_json(
        out / "folds.json",
        [
            {"fold": i, "train": table.index[a].tolist(), "evaluation": table.index[b].tolist()}
            for i, (a, b) in enumerate(splits)
        ],
    )
    results, crossfit = {}, {}
    for profile in profiles:
        augmented = profile != "full34"
        fields = profile_fields.get(profile, EXTRA_FIELDS)
        if augmented and not active_columns(table, [], True, fields):
            results[profile] = {"status": "no usable additional facts; paired refit skipped"}
            continue
        directory = out / profile
        directory.mkdir()
        pieces, details = [], []
        for i, (a, b) in enumerate(splits):
            rows, info = fit_partition(
                table.iloc[a],
                table.iloc[b],
                baseline,
                augmented,
                directory / f"fold_{i}.joblib",
                fields,
            )
            rows["outer_fold"] = i
            pieces.append(rows)
            details.append(info)
            print(f"{profile}: grouped fold {i + 1}/5 complete", flush=True)
        rows = pd.concat(pieces).loc[table.index]
        rows.to_csv(directory / "crossfit_predictions.csv")
        crossfit[profile] = rows
        results[profile] = {"crossfit": metrics(rows), "fold_details": details, "forward": {}}
        for term, train, test, purged in forward_partitions(table):
            predictions, info = fit_partition(
                train, test, baseline, augmented, directory / f"forward_{term}.joblib", fields
            )
            predictions.to_csv(directory / f"forward_{term}_predictions.csv")
            write_json(
                directory / f"forward_{term}_membership.json",
                {"train": train.index.tolist(), "evaluation": test.index.tolist()},
            )
            results[profile]["forward"][term] = {
                "metrics": metrics(predictions),
                "details": info,
                "purged_requests": purged,
            }
            print(f"{profile}: forward {term} complete", flush=True)
        depth = choose_depth(table, baseline, augmented, fields)
        columns = active_columns(table, baseline, augmented, fields)
        enc = trees.Encoder().fit(table, columns)
        model = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, random_state=0)
        model.fit(enc.transform(table), table.decision)
        joblib.dump(
            {"encoder": enc, "tree": model, "research_only": True, "new_section_bar": 0.7},
            directory / "development_tree.joblib",
            compress=3,
        )
        (directory / "development_tree_rules.txt").write_text(
            export_text(model, feature_names=list(enc.transform(table).columns)), encoding="utf-8"
        )
        results[profile]["development_fit_depth"] = depth
    primary = manifest.get("primary_augmented", "checklist")
    if primary in crossfit:
        results["paired_student_bootstrap"] = {
            name: trees.student_bootstrap(
                (crossfit["full34"][name] == table.decision).to_numpy(),
                (crossfit[primary][name] == table.decision).to_numpy(),
                table.student.to_numpy(),
            )
            for name in ("tree", "forest", "boosting")
        }
    if "availability35" in crossfit and primary in crossfit:
        results["catalogue_vs_availability_student_bootstrap"] = {
            name: trees.student_bootstrap(
                (crossfit["availability35"][name] == table.decision).to_numpy(),
                (crossfit[primary][name] == table.decision).to_numpy(),
                table.student.to_numpy(),
            )
            for name in ("tree", "forest", "boosting")
        }
    assert_hashes(manifest["source_and_code_sha256"])
    write_json(out / "results.json", results)
    lines = [
        "# " + manifest.get("study_title", "Retrospective checklist retraining"),
        "",
        "Same original 930 development targets; current reconstructed full34 control.",
        "Historical schedule/capacity timing and master editing history remain uncertified. No final holdout scored.",
        "",
        "| Profile | Model | Accuracy | Balanced accuracy | Macro F1 |",
        "|---|---|---:|---:|---:|",
    ]
    for profile in profiles:
        for name, values in results[profile].get("crossfit", {}).items():
            lines.append(
                f"| {profile} | {name} | {values['accuracy']:.2f}% | {values['balanced_accuracy']:.2f}% | {values['macro_f1']:.2f}% |"
            )
    lines += [
        "",
        f"Verified evidence records: {manifest['verification']['accepted_records']}.",
        "Usable extra fields: " + ", ".join(manifest["available_extra_fields"]) + ".",
        "",
        "Candidate-level allocation comparisons and verified missing facts still require department evidence.",
    ]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(
        out / "completed.json",
        {"results_sha256": sha256(out / "results.json"), "sources_unchanged": True},
    )
    print(f"Report: {out / 'report.md'}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical-research", action="store_true", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--run-prepared", action="store_true")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--original", type=Path)
    parser.add_argument("--raw-root", type=Path)
    parser.add_argument("--evidence", type=Path)
    args = parser.parse_args()
    if args.run_prepared:
        run(args.out)
    else:
        if any(v is None for v in (args.root, args.original, args.raw_root)):
            parser.error("Preparation needs --root, --original and --raw-root")
        prepare(
            args.root,
            args.original,
            args.raw_root,
            args.out,
            Path(__file__).resolve().parents[2],
            args.evidence,
        )


if __name__ == "__main__":
    main()

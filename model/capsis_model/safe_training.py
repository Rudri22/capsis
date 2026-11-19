"""Guarded form-only classifier reruns, with explicit source and fold contracts.

The source contract is the pipeline's master-form export. These checks prevent
known computational leakage paths; they cannot certify that source answers were
never edited after submission. Reconstructed occupancy, schedules, candidate
inventories, manual CRN corrections and staff-added rows are not training inputs.
"""

import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.tree import export_text

from . import trees
from .data import DEV_TERMS, TEST_TERM
from .form_features import PROFILES, add_context

FEATURES = ("major", "class_raw", "error_type")
REQUEST_COLUMNS = (
    "request_id",
    "term_code",
    "student",
    "course",
    *FEATURES,
    "staff_added",
    "n_submissions",
    "start_time",
    "completion_time",
)
LABEL_COLUMNS = (
    "request_id",
    "term_code",
    "student",
    "course",
    "outcome",
    "label_source",
    "section_from",
)


def _read_development(path, columns):
    parts = []
    for chunk in pd.read_csv(
        path, usecols=list(columns), dtype=str, keep_default_na=False, chunksize=4096
    ):
        term = pd.to_numeric(chunk.term_code, errors="coerce")
        if term.isna().any():
            raise ValueError(f"{path.name}: invalid term identifiers")
        part = chunk.loc[term.isin(DEV_TERMS)].copy()
        part["term_code"] = term.loc[part.index].astype(int)
        parts.append(part)
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)


def load_form_table(clean):
    """Read only form answers and label columns; never open the other exports."""
    clean = Path(clean)
    req = _read_development(clean / "requests.csv", REQUEST_COLUMNS)
    dec = _read_development(clean / "decisions.csv", LABEL_COLUMNS)
    for name, frame in (("requests", req), ("decisions", dec)):
        for column in ("request_id", "student", "course"):
            frame[column] = frame[column].str.strip()
        frame["course"] = frame.course.str.upper().str.replace(r"\s+", " ", regex=True)
        if frame.request_id.str.strip().eq("").any() or not frame.request_id.is_unique:
            raise ValueError(f"{name}: duplicate or empty request identifiers")
        if frame.student.str.strip().eq("").any() or frame.course.str.strip().eq("").any():
            raise ValueError(f"{name}: student/course identifiers are missing")
    indexed = req.set_index("request_id")
    if not dec.request_id.isin(indexed.index).all():
        raise ValueError("Decisions contain unlinked development requests")
    for col in ("term_code", "student", "course"):
        if dec[col].ne(dec.request_id.map(indexed[col])).any():
            raise ValueError(f"Decision {col} disagrees with its request")
    # Master-form presence is checked before label selection. Staff-tab answers
    # and cross-tab OR'ed note/petition flags have no assured prediction-time lineage.
    staff = req.staff_added.str.lower().str.strip()
    if not staff.isin(["true", "false"]).all():
        raise ValueError("staff_added must contain explicit true/false source flags")
    submissions = pd.to_numeric(req.n_submissions, errors="coerce")
    if submissions.isna().any() or submissions.lt(0).any() or submissions.mod(1).ne(0).any():
        raise ValueError("Invalid master-form submission counts")
    completed = pd.to_datetime(req.completion_time, errors="coerce", format="mixed", utc=True)
    started = pd.to_datetime(req.start_time, errors="coerce", format="mixed", utc=True)
    timestamp = completed.fillna(started)
    malformed = (req.completion_time.str.strip().ne("") & completed.isna()) | (
        req.start_time.str.strip().ne("") & started.isna()
    )
    if malformed.any() or (completed.notna() & started.notna() & completed.lt(started)).any():
        raise ValueError("Malformed or inverted form submission timestamps")
    master = staff.eq("false") & submissions.ge(1) & timestamp.notna()
    clean_req = req.loc[master].copy()
    if clean_req.duplicated(["term_code", "student", "course"]).any():
        raise ValueError("Duplicate student/course submissions must be reconciled before training")
    joined = clean_req.merge(
        dec, on=["request_id", "term_code", "student", "course"], how="left", validate="one_to_one"
    )
    labelled = joined.outcome.isin(trees.DECISIONS)
    selected = joined.loc[labelled].copy()
    table = selected.set_index("request_id")[["term_code", "student", "course", *FEATURES]].copy()
    table["decision"] = selected.set_index("request_id").outcome.map(trees.DECISIONS)
    table["label_flagged"] = selected.set_index("request_id").label_source.eq(
        "schedule"
    ) | selected.set_index("request_id").section_from.eq("assumed_requested")
    if table.empty or table.student.nunique() < 3 or table.decision.nunique() < 2:
        raise ValueError("Need at least three development students and two labelled classes")
    if table.term_code.eq(TEST_TERM).any():
        raise ValueError("Protected term reached form-only training")
    audit = {
        "development_requests": len(req),
        "master_form_requests": int(master.sum()),
        "excluded_staff_or_undated_requests": int((~master).sum()),
        "excluded_unresolved_or_non_target_outcomes": int((~labelled).sum()),
        "labelled_requests": len(table),
        "students": int(table.student.nunique()),
        "class_counts": {k: int(v) for k, v in table.decision.value_counts().items()},
        "input_policy": "form-only",
        "feature_columns": list(FEATURES),
        "source_contract": "master-form answers in requests.csv; source editing history is not certified",
        "excluded_sources": [
            "options",
            "sections",
            "enrollments",
            "overrides",
            "resis",
            "schedule_reconstructions",
        ],
    }
    return table, audit


def _split(train, test):
    if train.empty or test.empty:
        raise ValueError("An evaluation split has an empty training or validation part")
    if set(train.index) & set(test.index) or set(train.student) & set(test.student):
        raise ValueError("Training and validation requests/students overlap")
    if train.term_code.eq(TEST_TERM).any() or test.term_code.eq(TEST_TERM).any():
        raise ValueError("Protected term reached an evaluation split")


def fold_plan(table, seed):
    plan = []
    for number, (a, b) in enumerate(trees._groups_folds(table, 5, seed), 1):
        train, test = table.iloc[a], table.iloc[b]
        _split(train, test)
        plan.append(("student-crossfit", number, train, test, 0))
    # Strict forward check: only earlier terms, and students in the target term
    # cannot also appear in training. No backward diagnostic masquerades as forward.
    for term in sorted(table.term_code.unique())[1:]:
        test = table[table.term_code.eq(term)]
        earlier = table[table.term_code.lt(term)]
        train = earlier[~earlier.student.isin(test.student)]
        if train.empty:
            raise ValueError(f"Forward split {term} has no training rows after student isolation")
        _split(train, test)
        if train.term_code.max() >= test.term_code.min():
            raise ValueError("Forward split violates time order")
        plan.append(("forward-term", int(term), train, test, len(earlier) - len(train)))
    return plan


def _depth(train, columns, depths, leaf, weighting, seed):
    if train.student.nunique() < 2:
        return min(depths), "fixed smallest depth; insufficient groups for inner validation"
    return trees.pick_depth(
        train, columns, depths, leaf, weighting, seed
    ), "inner student-grouped validation"


def _metrics(truth, prediction, flagged):
    truth, prediction = np.asarray(truth), np.asarray(prediction)
    unflagged = ~np.asarray(flagged, dtype=bool)
    return {
        "requests": len(truth),
        "accuracy": float(accuracy_score(truth, prediction) * 100),
        "balanced_accuracy": float(balanced_accuracy_score(truth, prediction) * 100),
        "macro_f1": float(
            f1_score(truth, prediction, labels=trees.ORDER, average="macro", zero_division=0) * 100
        ),
        "accuracy_unflagged": float(accuracy_score(truth[unflagged], prediction[unflagged]) * 100)
        if unflagged.any()
        else None,
        "confusion": confusion_matrix(truth, prediction, labels=trees.ORDER).tolist(),
    }


def run_form_only(
    clean,
    out,
    *,
    depths=(2, 3, 4, 5),
    leaf=5,
    weighting="none",
    seed=0,
    new_section_bar=0.7,
    quick=False,
    train_without_flagged=False,
    preflight_only=False,
    expected_source_hashes=None,
    feature_profile="form-only",
):
    """Validate before fitting; save fold provenance and refuse to overwrite runs."""
    if (
        not depths
        or any(type(d) is not int or d <= 0 for d in depths)
        or type(leaf) is not int
        or leaf < 1
    ):
        raise ValueError("Depths and minimum leaf size must be positive integers")
    if weighting not in ("none", "mild", "balanced"):
        raise ValueError("Unknown class weighting")
    if feature_profile not in PROFILES:
        raise ValueError("Unknown form feature profile")
    if (
        isinstance(new_section_bar, bool)
        or not np.isfinite(new_section_bar)
        or not 0 <= new_section_bar <= 1
    ):
        raise ValueError("New-section threshold must be between zero and one")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Seed must be an integer between 0 and 2**32-1")
    destination = Path(out)
    if destination.exists():
        raise ValueError("Choose a fresh output directory; previous runs cannot be overwritten")
    source = Path(clean).resolve()
    if destination.resolve() == source or source in destination.resolve().parents:
        raise ValueError("Output must be outside the source data directory")
    files = {name: source / name for name in ("requests.csv", "decisions.csv")}
    code_files = (__file__, trees.__file__, Path(__file__).with_name("data.py"),
                  Path(__file__).with_name("form_features.py"))

    def code_hashes():
        return {Path(p).name: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in code_files}

    def hashes():
        return {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in files.items()}

    before = hashes()
    code_before = code_hashes()
    if expected_source_hashes is not None and before != expected_source_hashes:
        raise ValueError("Inputs changed since the approved preflight")
    table, audit = load_form_table(source)
    table = add_context(table)
    columns = list(PROFILES[feature_profile])
    audit["feature_columns"] = columns
    audit["feature_profile"] = feature_profile
    plan = fold_plan(table, seed)
    # Validate every effective training cohort before any estimator is fitted.
    for _, _, train, test, _ in plan:
        effective = train[~train.label_flagged] if train_without_flagged else train
        _split(effective, test)
        if effective.student.nunique() >= 2:
            for a, b in trees._groups_folds(effective, 5, seed):
                _split(effective.iloc[a], effective.iloc[b])
    if before != hashes():
        raise ValueError("Inputs changed during preflight")
    config = {
        "input_policy": "form-only",
        "depths": list(depths),
        "min_samples_leaf": leaf,
        "weighting": weighting,
        "seed": seed,
        "new_section_bar": new_section_bar,
        "quick": quick,
        "train_without_flagged": train_without_flagged,
        "preflight_only": preflight_only,
        "features": columns,
        "feature_profile": feature_profile,
        "development_terms": list(DEV_TERMS),
        "protected_term": TEST_TERM,
        "class_order": list(trees.ORDER),
    }
    # Preflight includes private fold membership, so it stays in ignored outputs.
    membership = [
        {
            "evaluation": name,
            "fold": number,
            "train_request_ids": list(train.loc[~train.label_flagged].index)
            if train_without_flagged
            else list(train.index),
            "validation_request_ids": list(test.index),
            "purged_prior_student_requests": purged,
        }
        for name, number, train, test, purged in plan
    ]
    result = {"config": config, "preflight": audit, "evaluations": {}}
    predictions = []
    previous_bar = trees.NEW_SECTION_BAR
    try:
        trees.NEW_SECTION_BAR = new_section_bar if new_section_bar > 0 else None
        if not preflight_only:
            for name, number, train, test, purged in plan:
                if train_without_flagged:
                    train = train[~train.label_flagged]
                depth, method = _depth(train, columns, depths, leaf, weighting, seed)
                predicted, _ = trees.fit_predict(
                    train, test, columns, depth, leaf, weighting, seed, quick
                )
                key = f"{name}:{number}"
                result["evaluations"][key] = {
                    "depth": depth,
                    "selection": method,
                    "train_requests": len(train),
                    "validation_requests": len(test),
                    "purged_prior_student_requests": purged,
                    "models": {
                        model: _metrics(test.decision, values, test.label_flagged)
                        for model, values in predicted.items()
                    },
                }
                for offset, rid in enumerate(test.index):
                    predictions.append(
                        {
                            "evaluation": name,
                            "fold": number,
                            "request_id": rid,
                            "student": test.at[rid, "student"],
                            "term_code": int(test.at[rid, "term_code"]),
                            "decision": test.at[rid, "decision"],
                            **{model: str(values[offset]) for model, values in predicted.items()},
                        }
                    )
            final = table[~table.label_flagged] if train_without_flagged else table
            depth, method = _depth(final, columns, depths, leaf, weighting, seed)
            _, fitted = trees.fit_predict(
                final, final.head(1), columns, depth, leaf, weighting, seed, quick
            )
            result["refit"] = {"depth": depth, "selection": method, "requests": len(final)}
    finally:
        trees.NEW_SECTION_BAR = previous_bar
    after = hashes()
    if before != after:
        raise ValueError("Inputs changed during fitting; results were not saved")
    if code_before != code_hashes():
        raise ValueError("Training code changed during the run; results were not saved")
    destination.mkdir(parents=True)
    (destination / "preflight.json").write_text(
        json.dumps({"audit": audit, "folds": membership}, indent=2) + "\n", encoding="utf-8"
    )
    if not preflight_only:
        pd.DataFrame(predictions).to_csv(destination / "predictions.csv", index=False)
        joblib.dump(fitted, destination / "models.joblib")
        names = fitted["encoder"].transform(final.head(1)).columns.tolist()
        rules = export_text(fitted["tree"], feature_names=names, show_weights=True)
        (destination / "tree_rules.txt").write_text(rules, encoding="utf-8")
    (destination / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# Guarded form-only classifier run",
        "",
        audit["source_contract"],
        "",
        "Reconstructed schedules, occupancy, post-decision inventories and staff-added answers were excluded.",
        f"Form-derived profile {feature_profile}: {', '.join(columns)}. This is not the prior reconstructed full model.",
        "No real allocation feasibility or model superiority is established by this run.",
        "Student-crossfit pools development terms and is retrospective; only forward-term rows preserve chronological training/evaluation order.",
        "",
        f"Preflight: {audit['labelled_requests']} labelled requests; {audit['students']} students.",
        "",
        "| Evaluation | Model | Requests | Accuracy |",
        "|---|---|---:|---:|",
    ]
    for name, values in result["evaluations"].items():
        for model, metrics in values["models"].items():
            lines.append(
                f"| {name} | {model} | {metrics['requests']} | {metrics['accuracy']:.1f}% |"
            )
    if preflight_only:
        lines += ["", "Preflight only: no estimator was fitted."]
    (destination / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = {
        "source_sha256_before": before,
        "source_sha256_after": after,
        "configuration": config,
        "versions": {
            name: version(name) for name in ("numpy", "pandas", "scikit-learn", "scipy", "joblib")
        },
        "python": platform.python_version(),
        "code_sha256": code_before,
        "output_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in destination.iterdir()
            if p.is_file()
        },
    }
    (destination / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return result

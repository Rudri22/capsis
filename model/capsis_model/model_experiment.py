"""Predeclared classifier-only development selection; allocation evidence stays separate."""

import hashlib
import itertools
import json
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text

from . import trees
from .data import DEV_TERMS
from .form_features import PROFILES, add_context
from .safe_training import _metrics, _split, fold_plan, load_form_table


@dataclass(frozen=True)
class Setting:
    profile: str
    depth: int
    leaf: int
    weighting: str
    bar: float


def settings(
    profiles=tuple(PROFILES),
    depths=(2, 3, 4, 5, 6),
    leaves=(5, 10, 20),
    weightings=("none", "mild", "balanced"),
    bars=(0.7, 0.85),
):
    return [
        Setting(*values) for values in itertools.product(profiles, depths, leaves, weightings, bars)
    ]


def matrix_metrics(matrix):
    matrix = np.asarray(matrix)
    if matrix.shape != (4, 4) or (matrix < 0).any() or matrix.sum() == 0:
        raise ValueError("Metrics need a nonempty four-class confusion matrix")
    diag, rows, cols = matrix.diagonal(), matrix.sum(1), matrix.sum(0)
    recall = np.divide(diag, rows, out=np.zeros(4, dtype=float), where=rows > 0)
    precision = np.divide(diag, cols, out=np.zeros(4, dtype=float), where=cols > 0)
    f1 = np.divide(2 * diag, rows + cols, out=np.zeros(4, dtype=float), where=rows + cols > 0)
    return {
        "requests": int(matrix.sum()),
        "accuracy": float(100 * diag.sum() / matrix.sum()),
        "balanced_accuracy": float(100 * recall[rows > 0].mean()),
        "macro_f1": float(100 * f1.mean()),
        "recall": dict(zip(trees.ORDER, (100 * recall).tolist(), strict=True)),
        "precision": dict(zip(trees.ORDER, (100 * precision).tolist(), strict=True)),
        "confusion": matrix.astype(int).tolist(),
    }


def recommendation_codes(model, probability, bar):
    """Same action rule as trees.recommend; caller reuses probabilities across bars."""
    classes = list(model.classes_)
    if "new section" not in classes:
        chosen = probability.argmax(axis=1)
    else:
        j = classes.index("new section")
        other = probability.copy()
        other[:, j] = -1
        chosen = np.where(probability[:, j] >= bar, j, other.argmax(axis=1))
    mapping = np.array([trees.ORDER.index(c) for c in classes])
    return mapping[chosen]


def select_setting(train, seed=0, candidates=None):
    """Only this training partition is visible during profile/parameter selection."""
    candidates = settings() if candidates is None else list(candidates)
    if not candidates or train.empty or not train.term_code.isin(DEV_TERMS).all():
        raise ValueError("Selection needs development training rows and a nonempty declared grid")
    if any(c not in settings() for c in candidates):
        raise ValueError("Candidate settings must belong to the declared bounded grid")
    if train.student.nunique() < 2:
        conservative = min(
            candidates, key=lambda c: (list(PROFILES).index(c.profile), c.depth, -c.leaf)
        )
        return conservative, {
            "method": "fixed setting: insufficient inner student groups",
            "ranked": [],
        }
    splits = trees._groups_folds(train, 5, seed)
    matrices = {c: np.zeros((4, 4), dtype=np.int64) for c in candidates}
    grouped = {}
    for setting in candidates:
        grouped.setdefault(
            (setting.profile, setting.depth, setting.leaf, setting.weighting), []
        ).append(setting)
    for a, b in splits:
        fit, valid = train.iloc[a], train.iloc[b]
        _split(fit, valid)
        encodings = {}
        for profile in dict.fromkeys(c.profile for c in candidates):
            columns = list(PROFILES[profile])
            encoder = trees.Encoder().fit(fit, columns)
            encodings[profile] = encoder.transform(fit), encoder.transform(valid)
        weights = {
            name: trees._weights(fit.decision, name) for name in {c.weighting for c in candidates}
        }
        truth = valid.decision.map(dict(zip(trees.ORDER, range(4), strict=True))).to_numpy()
        for (profile, depth, leaf, weighting), related in grouped.items():
            xa, xb = encodings[profile]
            model = DecisionTreeClassifier(
                max_depth=depth, min_samples_leaf=leaf, random_state=seed
            )
            model.fit(xa, fit.decision, sample_weight=weights[weighting])
            probability = model.predict_proba(xb)
            for setting in related:
                codes = recommendation_codes(model, probability, setting.bar)
                matrices[setting] += np.bincount(4 * truth + codes, minlength=16).reshape(4, 4)
    scored = [(c, matrix_metrics(m)) for c, m in matrices.items()]

    def rank(item):
        c, m = item
        return (
            round(m["macro_f1"], 10),
            round(m["balanced_accuracy"], 10),
            round(m["accuracy"], 10),
            -list(PROFILES).index(c.profile),
            -c.depth,
            c.leaf,
            -["none", "mild", "balanced"].index(c.weighting),
            -c.bar,
        )

    scored.sort(key=rank, reverse=True)
    return scored[0][0], {
        "method": "inner student-grouped four-class macro F1",
        "candidate_count": len(candidates),
        "ranked": [{"setting": asdict(c), "metrics": m} for c, m in scored[:10]],
    }


def transfer_plan(table, seed):
    plan = []
    for number, (a, b) in enumerate(trees._groups_folds(table, 5, seed, by="course"), 1):
        earlier, test = table.iloc[a], table.iloc[b]
        train = earlier[~earlier.student.isin(test.student)]
        _split(train, test)
        if set(train.course) & set(test.course):
            raise ValueError("Course transfer folds overlap")
        plan.append(("course-transfer", number, train, test, len(earlier) - len(train)))
    return plan


def explain_tree(model, encoded, encoder):
    """Per-row model paths, without inventing departmental reasons or calibrated probabilities."""
    names = list(encoded.columns)
    outputs = []
    level_names = {1: "E1", 2: "E2", 3: "E3", 4: "E4", 5: "GR", 6: "PhD"}
    for offset in range(len(encoded)):
        row = encoded.iloc[[offset]]
        path = model.decision_path(row).indices
        conditions = []
        for node in path:
            if model.tree_.children_left[node] < 0:
                continue
            feature = names[model.tree_.feature[node]]
            threshold = model.tree_.threshold[node]
            value = float(row.iloc[0, model.tree_.feature[node]])
            if np.isnan(value):
                conditions.append(f"{feature} not reported; learned missing-value branch")
            elif feature == "class_level_form":
                boundary = int(np.floor(threshold))
                conditions.append(
                    f"reported class {level_names.get(boundary, boundary)} or below"
                    if value <= threshold
                    else f"reported class {level_names.get(boundary + 1, boundary + 1)} or above"
                )
            elif feature == "course_level_form":
                boundary = int(np.floor(threshold / 100) * 100)
                conditions.append(
                    f"course level {boundary} or below"
                    if value <= threshold
                    else f"course level {boundary + 100} or above"
                )
            elif feature in ("course_lab_suffix_form", "course_topic_suffix_form"):
                kind = "L suffix" if feature == "course_lab_suffix_form" else "topic suffix"
                conditions.append(f"course code {'has' if value > threshold else 'has no'} {kind}")
            elif "=" in feature:
                field, category = feature.split("=", 1)
                field = {
                    "requested_course_form": "requested course",
                    "class_raw": "raw class answer",
                }.get(field, field)
                if category == trees.UNKNOWN:
                    category = "an unreported answer"
                elif category == "other":
                    category = "a category too rare or unseen in training"
                conditions.append(f"{field} {'is' if value > threshold else 'is not'} {category}")
            else:
                conditions.append(
                    f"{feature} {'at most' if value <= threshold else 'above'} {threshold:g}"
                )
        leaf = int(model.apply(row)[0])
        outputs.append(
            (
                "; ".join(conditions) or "No split; training-part class distribution",
                int(model.tree_.n_node_samples[leaf]),
            )
        )
    return outputs


def run_nested(
    clean,
    out,
    *,
    seed=0,
    references=True,
    train_without_flagged=False,
    course_transfer=False,
    candidates=None,
    expected_source_hashes=None,
):
    """Evaluate the declared selection procedure; never select on outer results."""
    destination, source = Path(out), Path(clean)
    if destination.exists():
        raise ValueError("Nested experiment output must be a fresh directory")
    if (
        source.resolve() == destination.resolve()
        or source.resolve() in destination.resolve().parents
    ):
        raise ValueError("Experiment outputs must be outside source data")
    files = {name: source / name for name in ("requests.csv", "decisions.csv")}
    code = [
        Path(__file__),
        Path(trees.__file__),
        Path(__file__).with_name("safe_training.py"),
        Path(__file__).with_name("form_features.py"),
        Path(__file__).with_name("data.py"),
    ]

    def hashes():
        return {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in files.items()}

    def code_hashes():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in code}

    before, code_before = hashes(), code_hashes()
    if expected_source_hashes is not None and before != expected_source_hashes:
        raise ValueError("Nested experiment inputs differ from the frozen baseline")
    table, audit = load_form_table(source)
    table = add_context(table)
    plan = transfer_plan(table, seed) if course_transfer else fold_plan(table, seed)
    declared = settings() if candidates is None else list(candidates)
    result = {
        "config": {
            "seed": seed,
            "references": references,
            "train_without_flagged": train_without_flagged,
            "course_transfer": course_transfer,
            "grid": [asdict(c) for c in declared],
            "selection_scope": "classifier diagnostic; allocation-plan selection pending",
        },
        "preflight": audit,
        "evaluations": {},
    }
    membership, predictions = [], []
    for name, number, train, test, purged in plan:
        fit = train.loc[~train.label_flagged] if train_without_flagged else train
        _split(fit, test)
        print(
            f"Nested seed={seed} {name}:{number}: {len(fit)} train / {len(test)} validation",
            flush=True,
        )
        chosen, selection = select_setting(fit, seed, declared)
        columns = list(PROFILES[chosen.profile])
        encoder = trees.Encoder().fit(fit, columns)
        xa, xb = encoder.transform(fit), encoder.transform(test)
        fitted = trees.models(chosen.depth, chosen.leaf, seed, quick=not references)
        predicted = {"majority": np.repeat(fit.decision.value_counts().idxmax(), len(test))}
        for model, estimator in fitted.items():
            estimator.fit(
                xa, fit.decision, sample_weight=trees._weights(fit.decision, chosen.weighting)
            )
            predicted[model] = (
                trees.recommend(estimator, xb, bar=chosen.bar)
                if model == "tree"
                else estimator.predict(xb)
            )
        probability = fitted["tree"].predict_proba(xb)
        paths = explain_tree(fitted["tree"], xb, encoder)
        key = f"{name}:{number}"
        result["evaluations"][key] = {
            "setting": asdict(chosen),
            "selection": selection,
            "train_requests": len(fit),
            "validation_requests": len(test),
            "purged_prior_student_requests": purged,
            "models": {
                model: _metrics(test.decision, values, test.label_flagged)
                for model, values in predicted.items()
            },
        }
        membership.append(
            {
                "evaluation": name,
                "fold": number,
                "train_request_ids": list(fit.index),
                "validation_request_ids": list(test.index),
            }
        )
        for offset, rid in enumerate(test.index):
            row = {
                "evaluation": name,
                "fold": number,
                "request_id": rid,
                "student": test.at[rid, "student"],
                "course": test.at[rid, "course"],
                "term_code": int(test.at[rid, "term_code"]),
                "decision": test.at[rid, "decision"],
                "label_flagged": bool(test.at[rid, "label_flagged"]),
                "tree_rule": paths[offset][0],
                "training_leaf_support": paths[offset][1],
                **{model: str(values[offset]) for model, values in predicted.items()},
                **asdict(chosen),
            }
            for action in trees.ORDER:
                classes = list(fitted["tree"].classes_)
                row["tree_score_" + action.replace(" ", "_")] = (
                    float(probability[offset, classes.index(action)]) if action in classes else 0.0
                )
            predictions.append(row)
        print(f"Selected {asdict(chosen)}", flush=True)
    if not course_transfer:
        fit = table[~table.label_flagged] if train_without_flagged else table
        chosen, selection = select_setting(fit, seed, declared)
        columns = list(PROFILES[chosen.profile])
        encoder = trees.Encoder().fit(fit, columns)
        fitted = trees.models(chosen.depth, chosen.leaf, seed, quick=not references)
        for estimator in fitted.values():
            estimator.fit(
                encoder.transform(fit),
                fit.decision,
                sample_weight=trees._weights(fit.decision, chosen.weighting),
            )
        fitted["encoder"] = encoder
        result["refit"] = {"setting": asdict(chosen), "selection": selection}
    if before != hashes() or code_before != code_hashes():
        raise ValueError("Inputs or code changed during nested experiment; results were not saved")
    destination.mkdir(parents=True)
    frame = pd.DataFrame(predictions)
    frame.to_csv(destination / "predictions.csv", index=False)
    (destination / "folds.json").write_text(
        json.dumps(membership, indent=2) + "\n", encoding="utf-8"
    )
    if not course_transfer:
        joblib.dump(fitted, destination / "models.joblib")
        (destination / "tree_rules.txt").write_text(
            export_text(fitted["tree"], feature_names=list(encoder.transform(fit.head(1)).columns)),
            encoding="utf-8",
        )
    cross = frame[frame.evaluation.eq("student-crossfit")].copy()
    if not cross.empty:
        cross["review_priority"] = np.select(
            [
                cross.decision.eq("rejected") & cross.tree.ne("rejected"),
                cross.decision.ne("rejected") & cross.tree.eq("rejected"),
                cross.decision.ne(cross.tree),
            ],
            [0, 1, 2],
            default=3,
        )
        review = pd.concat(
            [
                cross[cross.review_priority.lt(3)],
                cross[cross.review_priority.eq(3)].sample(
                    n=min(20, int(cross.review_priority.eq(3).sum())), random_state=seed
                ),
            ]
        )
        review["department_reason"] = (
            "Not established by structured outcome label; human evidence review required"
        )
        review["actual_course_access_effect"] = (
            "unverified; action label is not proof of a new course grant"
        )
        review.sort_values(["review_priority", "request_id"]).to_csv(
            destination / "human_review_cases.csv", index=False
        )
    (destination / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    manifest = {
        "input_sha256_before": before,
        "input_sha256_after": hashes(),
        "code_sha256": code_before,
        "versions": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "scipy", "joblib")},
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

"""Rebuild shared capacity inputs, evaluate a fixed recipe, and export a safe tree.

Run with --source pointing to the verified PR70 preparation checkout and --output
pointing to a NEW private directory. Student-level inputs/outputs stay there.
Neither Fall labels nor department decisions enter feature preparation or fitting.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.tree import DecisionTreeClassifier

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capsis_model.shared_capacity_features import BASIS, CAPACITY_INPUTS, rebuild

ROOT = Path(__file__).resolve().parents[2]
NAME = "Shared Capacity 10 v1"
REVISION = "6043ccc73be343a4e07f67b7217c367b66167574"
LABELS = ["requested section", "another section", "new section", "rejected"]
RECIPE = {"max_depth": 5, "min_samples_leaf": 5, "class_weight": None, "random_state": 0}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encode(table, columns, levels, unknown):
    result = {}
    for field in columns:
        if field not in levels:
            result[field] = pd.to_numeric(table[field], errors="coerce").astype(float)
            continue
        values = table[field].fillna("unknown").astype(str).str.strip()
        values = values.replace(dict.fromkeys(["", "nan", "None", "NA", "<NA>", "NaN"], "unknown"))
        for category in levels[field]:
            result[f"{field}={category}"] = values.eq(category).astype(float)
        result[f"{field}=other"] = (~values.isin(levels[field]) & values.ne("unknown")).astype(float)
        if unknown[field]:
            result[f"{field}=unknown"] = values.eq("unknown").astype(float)
    return pd.DataFrame(result, index=table.index)


def fit(table, columns):
    majors = table.major.fillna("unknown").astype(str).str.strip()
    majors = majors.replace(dict.fromkeys(["", "nan", "None", "NA", "<NA>", "NaN"], "unknown"))
    counts = majors[majors.ne("unknown")].value_counts()
    levels = {"major": sorted(counts[counts >= 10].index)}
    unknown = {"major": bool(majors.eq("unknown").any())}
    values = encode(table, columns, levels, unknown)
    tree = DecisionTreeClassifier(**RECIPE).fit(values, table.decision)
    return tree, levels, unknown


def predict(fitted, table, columns):
    tree, levels, unknown = fitted
    probabilities = tree.predict_proba(encode(table, columns, levels, unknown))
    classes = list(tree.classes_)
    if "new section" in classes:
        index = classes.index("new section")
        fallback = probabilities.copy()
        fallback[:, index] = -1
        return np.where(probabilities[:, index] >= .7, "new section",
                        np.array(classes)[fallback.argmax(axis=1)])
    return tree.predict(encode(table, columns, levels, unknown))


def export(fitted, table, columns, artifact_path, training_manifest):
    tree, levels, unknown = fitted
    names = list(encode(table, columns, levels, unknown))
    nodes = []
    for index in range(tree.tree_.node_count):
        if tree.tree_.children_left[index] < 0:
            probabilities = tree.tree_.value[index][0]
            classes = list(tree.classes_)
            chosen = int(probabilities.argmax())
            if "new section" in classes:
                new = classes.index("new section")
                if probabilities[new] >= .7:
                    chosen = new
                else:
                    other = probabilities.copy()
                    other[new] = -1
                    chosen = int(other.argmax())
            nodes.append({"recommendation": classes[chosen]})
        else:
            nodes.append({"feature": names[tree.tree_.feature[index]],
                          "threshold": float(tree.tree_.threshold[index]),
                          "missing_goes_left": bool(tree.tree_.missing_go_to_left[index]),
                          "left": int(tree.tree_.children_left[index]),
                          "right": int(tree.tree_.children_right[index])})
    artifact = {
        "format_version": 1, "model_name": NAME, "model_version": "shared-capacity-10-v1",
        "source_revision": REVISION, "capacity_basis": BASIS,
        "fitted_artifact_sha256": hashlib.sha256(artifact_path.read_bytes()).hexdigest(),
        "training_manifest_sha256": hashlib.sha256(json.dumps(training_manifest, sort_keys=True).encode()).hexdigest(),
        "input_columns": columns, "categorical_levels": levels,
        "categorical_has_unknown": unknown, "unknown_category": "unknown",
        "blank_category_values": ["", "nan", "None", "NA", "<NA>", "NaN", "unknown"],
        "new_section_threshold": .7, "nodes": nodes,
    }
    return artifact


def score(artifact, row):
    index = 0
    while "recommendation" not in artifact["nodes"][index]:
        node = artifact["nodes"][index]
        field, separator, category = node["feature"].partition("=")
        value = row[field]
        if separator:
            value = "unknown" if pd.isna(value) else str(value).strip()
            if value in artifact["blank_category_values"]:
                value = "unknown"
            value = float(value == category) if category != "other" else float(
                value != "unknown" and value not in artifact["categorical_levels"][field])
        else:
            value = float(value) if pd.notna(value) else np.nan
        value = np.float32(value)
        left = node["missing_goes_left"] if np.isnan(value) else value <= node["threshold"]
        index = node["left"] if left else node["right"]
    return artifact["nodes"][index]["recommendation"]


def metrics(truth, predictions):
    return {"accuracy": accuracy_score(truth, predictions),
            "balanced_accuracy": balanced_accuracy_score(truth, predictions),
            "correct": int(np.sum(np.asarray(truth) == predictions)), "requests": len(truth),
            "predicted_counts": pd.Series(predictions).value_counts().to_dict(),
            "confusion_matrix": confusion_matrix(truth, predictions, labels=LABELS).tolist()}


def run(source, output):
    output.mkdir(parents=True, exist_ok=False)
    updated = source / "local-output/website-updated"
    competition = source / "local-output/website-competition"
    prepared = source / "local-output/website-input-prep"
    baseline_path = ROOT / "web/workflow/model_artifacts/pr70_tree.json"
    baseline = json.loads(baseline_path.read_bytes())
    columns = baseline["input_columns"]
    assert len(columns) == 10
    def read(path):
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    inventory = read(prepared / "sources/resis/sections.csv")
    meetings = read(prepared / "sources/resis/meetings.csv")
    tables, originals, manifest = {}, {}, {}
    for cohort in ("training", "fall"):
        original = pd.read_pickle(updated / f"{cohort}_updated.pkl")
        extra = pd.read_csv(competition / f"{cohort}-competition-features.csv",
                            dtype={"request_id": str}).set_index("request_id")
        original = original.drop(columns=extra.columns, errors="ignore").join(extra)
        if cohort == "training":
            requests = read(updated / "training_sources/requests.csv")
            candidates = read(updated / "training_candidates.csv")
        else:
            requests = read(prepared / "sources/clean/requests.csv")
            frame = pd.read_pickle(prepared / "features/fall_option_frame.pkl")
            candidates = frame[~frame.is_new_section_option.astype(bool)][
                ["request_id", "term_code", "option_id"]].drop_duplicates()
        evidence_path = competition / f"{cohort}-feature-evidence.csv"
        evidence = read(evidence_path).set_index("request_id")
        table, evidence, _ = rebuild(original, requests, candidates, evidence, inventory, meetings)
        if not table.decision.equals(original.decision) or not table.index.equals(original.index):
            raise ValueError("Feature rebuilding changed labels or cohort identities")
        untouched = [c for c in columns if c not in CAPACITY_INPUTS]
        pd.testing.assert_frame_equal(table[untouched], original[untouched])
        tables[cohort], originals[cohort] = table, original
        table.to_pickle(output / f"{cohort}_shared.pkl")
        evidence.to_csv(output / f"{cohort}_capacity_evidence.csv")
        manifest[cohort] = {
            "requests": len(table), "students": int(table.student.nunique()),
            "terms": sorted(table.term_code.astype(str).unique()),
            "changed": {c: int((~(table[c].eq(original[c]) |
                          (table[c].isna() & original[c].isna()))).sum()) for c in CAPACITY_INPUTS},
            "missing": {c: int(table[c].isna().sum()) for c in columns},
        }
    train, fall = tables["training"], tables["fall"]
    approved_path = source / "last_final_data/34 input clean data.csv"
    approved = pd.read_csv(approved_path, dtype={"request_id": str, "student": str}).set_index("request_id")
    expected = "39bcf4fb14f4d706837b7ae9c2d948033f5ccfc23e2c86c64939e0175255eabe"
    if hashlib.sha256(approved_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
        raise ValueError("The approved training source changed")
    pd.testing.assert_frame_equal(train[["decision", "student", "term_code", "course"]],
                                  approved[["decision", "student", "term_code", "course"]])
    if len(train) != 930 or train.student.nunique() != 470 or len(fall) != 188:
        raise ValueError("The approved training/evaluation cohorts changed")
    if "202710" in set(train.term_code.astype(str)):
        raise ValueError("Fall evaluation rows entered the training set")
    folds = list(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=0).split(
        train, train.decision, groups=train.student))
    validation = {}
    for name, table in (("baseline_inputs", originals["training"]), ("shared_inputs", train)):
        predictions = np.empty(len(table), dtype=object)
        for fit_ids, valid_ids in folds:
            assert not set(table.student.iloc[fit_ids]) & set(table.student.iloc[valid_ids])
            predictions[valid_ids] = predict(fit(table.iloc[fit_ids], columns), table.iloc[valid_ids], columns)
        validation[name] = metrics(table.decision, predictions)
    fitted = fit(train, columns)
    model_path = output / "shared_capacity_10.joblib"
    joblib.dump(fitted, model_path)
    artifact = export(fitted, train, columns, model_path, manifest["training"])
    predictions = predict(fitted, fall, columns)
    for table in (train, fall):
        expected = predict(fitted, table, columns)
        actual = np.array([score(artifact, row) for _, row in table.iterrows()])
        if not np.array_equal(expected, actual):
            raise ValueError("Safe JSON inference differs from the fitted tree")
    (output / "shared_capacity_tree.json").write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    old_predictions = np.array([score(baseline, row) for _, row in originals["fall"].iterrows()])
    original_refit = fit(originals["training"], columns)
    parity = int(np.sum(predict(original_refit, originals["fall"], columns) == old_predictions))
    if parity != len(fall):
        raise ValueError(
            "This environment does not reproduce the frozen baseline. "
            "Use model/requirements-shared-capacity.txt before comparing models."
        )
    report = {
        "model_name": NAME, "basis": BASIS, "recipe": {**RECIPE, "new_section_threshold": .7},
        "sklearn_version": sklearn.__version__, "labels": LABELS, "cohorts": manifest,
        "baseline_reproduction": {"matched": parity, "requests": len(fall)},
        "grouped_validation": validation,
        "fall": {"baseline": metrics(fall.decision, old_predictions),
                 "shared_capacity": metrics(fall.decision, predictions),
                 "always_requested": metrics(fall.decision, np.repeat("requested section", len(fall)))},
        "safe_json_parity": {"training": len(train), "fall": len(fall)},
        "source_hashes": {str(path.relative_to(source)): digest(path) for path in (
            updated / "training_updated.pkl", updated / "fall_updated.pkl",
            competition / "training-competition-features.csv", competition / "fall-competition-features.csv",
            prepared / "sources/resis/sections.csv", prepared / "sources/resis/meetings.csv")},
        "deployment_status": "candidate_only_requires_allocator_evaluation",
        "limitations": ["Post-semester enrollment capped at published limits is a simulation.",
                        "Missing capacity stays unknown; no department decisions or overrides fill it.",
                        "Fall is retrospective development evidence, not an untouched prospective test."]}
    (output / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    paired = json.loads((ROOT / ".local/fall-demo-pr70.json").read_bytes())
    for rid, entry in paired["requests"].items():
        row = fall.loc[rid]
        if (entry["student"], entry["course"]) != (row.student, row.course):
            raise ValueError("Prepared identity does not match the evaluated Fall request")
        entry["features"] = {field: None if pd.isna(row[field]) else
                             str(row[field]) if field == "major" else float(row[field])
                             for field in columns}
    raw_artifact = (output / "shared_capacity_tree.json").read_bytes().replace(b"\r\n", b"\n")
    paired.update({"artifact_sha256": hashlib.sha256(raw_artifact).hexdigest(),
                   "model_name": NAME, "capacity_basis": BASIS,
                   "evaluation_sha256": digest(output / "evaluation.json")})
    (output / "fall_model_inputs.json").write_text(json.dumps(paired, indent=2), encoding="utf-8")
    pd.DataFrame({"baseline": old_predictions, "shared_capacity": predictions,
                  "department": fall.decision}, index=fall.index).to_csv(output / "fall_predictions.csv")
    print(json.dumps({key: report[key] for key in ("cohorts", "baseline_reproduction", "grouped_validation", "fall")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source.resolve(), args.output.resolve())

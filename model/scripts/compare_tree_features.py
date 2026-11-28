"""Development-only tree feature comparison using a verified private backup.

The 11 fixed features were selected on the full development cohort and the
fixed-11 arm is consequently exploratory. The nested arm selects features
again within each inner and outer training partition.
"""
import argparse
import csv
import hashlib
import io
import json
import random
import sys
import zipfile
from collections import Counter
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score
from sklearn.tree import DecisionTreeClassifier


FIXED = {
    "asked_fill_rank", "asked_room_seats_left_at_open",
    "asked_section_registered_requesters", "class_level", "course_level",
    "course_total_requests_per_seat", "course_unmet_room", "major",
    "n_clash_free_options", "sections_of_course", "submit_rank",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, type=Path)
    parser.add_argument("--code-root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("Output already exists; choose a new file")
    with zipfile.ZipFile(args.backup) as archive:
        manifest = json.loads(archive.read("FREEZE_MANIFEST.json"))["files"]
        names = ["input_data/schema.json", "input_data/reference34.joblib",
                 "models/full34/crossfit_predictions.csv"]
        for name in names:
            if digest(archive.read(name)) != manifest[name]["sha256"]:
                raise ValueError(f"Backup hash mismatch: {name}")
        for name in ("__init__.py", "trees.py", "data.py", "cleaning.py"):
            path = args.code_root / "capsis_model" / name
            expected = manifest["project/model/capsis_model/" + name]["sha256"]
            if digest(path.read_bytes()) != expected:
                raise ValueError(f"Original model source hash mismatch: {name}")
        sys.path.insert(0, str(args.code_root.resolve()))
        from capsis_model import trees

        schema = json.loads(archive.read(names[0]))
        frame = joblib.load(io.BytesIO(archive.read(names[1])))
        with archive.open(names[2]) as raw:
            saved = list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig")))
    cols = schema["input_columns"]
    if len(cols) != 34 or len(FIXED) != 11 or not FIXED <= set(cols):
        raise ValueError("Unexpected feature schema")
    if len(frame) != 930 or not frame.index.is_unique or len(saved) != 930:
        raise ValueError("Unexpected cohort")
    frame.index = frame.index.map(str)
    if set(frame.index) != {r["request_id"] for r in saved}:
        raise ValueError("Saved folds differ from the reference cohort")
    rows = {r["request_id"]: r for r in saved}
    if any(str(frame.loc[k, "decision"]) != r["decision"] for k, r in rows.items()):
        raise ValueError("Saved labels differ from the reference table")

    def select(train):
        enc = trees.Encoder().fit(train, cols)
        x = enc.transform(train)
        selector = DecisionTreeClassifier(max_depth=4, min_samples_leaf=5, random_state=0)
        selector.fit(x, train.decision)
        used = set()
        for index in selector.tree_.feature:
            if index >= 0:
                used.add(x.columns[index].split("=", 1)[0])
        chosen = [c for c in cols if c in used]
        if not chosen:
            raise ValueError("Selector produced no splits; no reduced feature set")
        return chosen

    def fit(train, test, columns, depth):
        enc = trees.Encoder().fit(train, columns)
        model = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, random_state=0)
        model.fit(enc.transform(train), train.decision)
        return trees.recommend(model, enc.transform(test), bar=0.7)

    def choose(train, arm):
        partitions = []
        for a, b in trees._groups_folds(train, 5, 0):
            inner, val = train.iloc[a], train.iloc[b]
            selected = (cols if arm == "full34" else [c for c in cols if c in FIXED]
                        if arm == "fixed11" else select(inner))
            partitions.append((inner, val, selected))
        best_depth, best_score = 2, -1.0
        for depth in (2, 3, 4, 5):
            truth, pred = [], []
            for inner, val, selected in partitions:
                truth.extend(val.decision)
                pred.extend(fit(inner, val, selected, depth))
            score = accuracy_score(truth, pred)
            if score > best_score + 1e-9:
                best_depth, best_score = depth, score
        return best_depth

    predictions = {name: {} for name in ("full34", "nested", "fixed11")}
    details = []
    for fold in range(5):
        ids = [k for k, r in rows.items() if int(r["outer_fold"]) == fold]
        train_ids = [k for k, r in rows.items() if int(r["outer_fold"]) != fold]
        train, test = frame.loc[train_ids], frame.loc[ids]
        if set(train.student) & set(test.student):
            raise ValueError("Student appears in both train and held-out fold")
        info = {"fold": fold, "train": len(train), "test": len(test), "arms": {}}
        for arm in predictions:
            depth = choose(train, arm)
            chosen = (cols if arm == "full34" else [c for c in cols if c in FIXED]
                      if arm == "fixed11" else select(train))
            pred = fit(train, test, chosen, depth)
            predictions[arm].update(zip(ids, map(str, pred)))
            info["arms"][arm] = {"depth": depth, "inputs": chosen}
        details.append(info)
        print(f"Completed fold {fold + 1}/5", flush=True)

    order = list(frame.index)
    truth = np.array([str(frame.loc[k, "decision"]) for k in order])
    results = {}
    for arm, mapping in predictions.items():
        pred = np.array([mapping[k] for k in order])
        results[arm] = {
            "accuracy": float(accuracy_score(truth, pred)),
            "balanced_accuracy": float(balanced_accuracy_score(truth, pred)),
            "macro_f1": float(f1_score(truth, pred, average="macro", zero_division=0)),
            "correct": int(sum(truth == pred)),
            "per_class_recall": {
                c: float(np.mean(pred[truth == c] == c)) for c in sorted(set(truth))
            },
        }
    reference_matches = sum(predictions["full34"][k] == rows[k]["tree"] for k in order)
    groups = {}
    for k in order:
        groups.setdefault(str(frame.loc[k, "student"]), []).append(k)
    clusters = list(groups.values())
    rng = random.Random(20261128)
    for arm in ("nested", "fixed11"):
        gain = [
            sum((predictions[arm][k] == rows[k]["decision"]) -
                (predictions["full34"][k] == rows[k]["decision"]) for k in group)
            for group in clusters
        ]
        sizes = [len(g) for g in clusters]
        samples = []
        for _ in range(10000):
            index = rng.choices(range(len(clusters)), k=len(clusters))
            samples.append(sum(gain[i] for i in index) / sum(sizes[i] for i in index))
        samples.sort()
        results[arm]["difference_vs_full34"] = sum(gain) / sum(sizes)
        results[arm]["paired_student_bootstrap_95"] = [samples[249], samples[9749]]

    report = {
        "scope": "development only; 202710 not scored; fixed11 is post-hoc",
        "backup_sha256": digest(args.backup.read_bytes()),
        "reference_model_source_sha256": digest((args.code_root / "capsis_model/trees.py").read_bytes()),
        "script_sha256": digest(Path(__file__).read_bytes()),
        "rows": len(order), "students": len(groups), "full34_matches_saved_predictions": reference_matches,
        "bootstrap": {"seed": 20261128, "replicates": 10000, "refit": False},
        "results": results, "folds": details,
    }
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()


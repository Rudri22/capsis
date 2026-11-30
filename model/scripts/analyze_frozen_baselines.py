"""Compare saved out-of-fold predictions without printing student records.

Run with a trusted, integrity-verified original34 private backup ZIP. Bootstrap
intervals condition on saved predictions; they do not include model refitting.
"""

import argparse
import csv
import io
import json
import random
import zipfile
from collections import Counter, defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.backup) as archive:
        with archive.open("models/full34/crossfit_predictions.csv") as source:
            rows = list(csv.DictReader(io.TextIOWrapper(source, encoding="utf-8-sig")))
        results = json.loads(archive.read("provenance/reference_run/results.json"))["full34"]
    if not rows:
        raise ValueError("The saved predictions file is empty")

    groups = defaultdict(list)
    for row in rows:
        groups[row["student"]].append(row)
    fold_counts = Counter(len({r["outer_fold"] for r in group}) for group in groups.values())
    duplicates = len(rows) - len({r["request_id"] for r in rows})
    print(f"Requests: {len(rows)}; students: {len(groups)}; duplicate requests: {duplicates}")
    print(f"Students confined to one fold: {fold_counts.get(1, 0)}/{len(groups)}")

    for model in ("majority", "tree", "forest", "boosting"):
        matches = sum(r["decision"] == r[model] for r in rows)
        score = 100 * matches / len(rows)
        recorded = results["crossfit"][model]["accuracy"]
        print(
            f"{model}: {matches}/{len(rows)} = {score:.5f}%; matches record: "
            f"{abs(score - recorded) < 1e-9}"
        )

    rng = random.Random(20261128)
    students = list(groups.values())
    for model in ("forest", "boosting"):
        gains = [
            sum((r[model] == r["decision"]) - (r["tree"] == r["decision"]) for r in group)
            for group in students
        ]
        sizes = [len(group) for group in students]
        point = 100 * sum(gains) / sum(sizes)
        samples = []
        for _ in range(10000):
            indices = rng.choices(range(len(students)), k=len(students))
            samples.append(100 * sum(gains[i] for i in indices) / sum(sizes[i] for i in indices))
        samples.sort()
        print(
            f"{model} minus tree: {point:.2f} pp; 95% student-bootstrap interval: "
            f"[{samples[249]:.2f}, {samples[9749]:.2f}] pp"
        )
    print("Bootstrap: 10,000 resamples; seed 20261128; models not refitted.")


if __name__ == "__main__":
    main()


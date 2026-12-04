import argparse
import hashlib
import json
import random
from collections import defaultdict
from pathlib import Path

FIELDS = ("offered", "preferred_offer", "exact_crn")
TEN = "Decision tree + allocator (ours)"
THREE = "Three-input learned tree control + allocator"


def compare(three, ten, draws=2000):
    if set(three) != set(ten) or not three:
        raise ValueError("Expected the same nonempty request cohort for both models")
    paired = defaultdict(lambda: [0] * (len(FIELDS) + 1))
    metrics = {field: {"three_only": 0, "ten_only": 0, "both": 0} for field in FIELDS}
    for key in sorted(three):
        first, second = three[key], ten[key]
        if first["student"] != second["student"] or first["course"] != second["course"]:
            raise ValueError("Student and course must match between arms")
        cluster = paired[first["student"]]
        cluster[-1] += 1
        for index, field in enumerate(FIELDS):
            first_value, second_value = first[field], second[field]
            if type(first_value) is not bool or type(second_value) is not bool:
                raise ValueError(f"{field} requires a recorded boolean in each arm")
            cluster[index] += first_value - second_value
            metrics[field]["three_only"] += first_value and not second_value
            metrics[field]["ten_only"] += second_value and not first_value
            metrics[field]["both"] += first_value and second_value

    groups = list(paired.values())
    rng = random.Random(0)
    samples = [[] for _ in FIELDS]
    for _ in range(draws):
        selected = rng.choices(groups, k=len(groups))
        n = sum(row[-1] for row in selected)
        for index, values in enumerate(samples):
            values.append(100 * sum(row[index] for row in selected) / n)
    for index, field in enumerate(FIELDS):
        item = metrics[field]
        ordered = sorted(samples[index])
        item["three_minus_ten_pp"] = round(
            100 * (item["three_only"] - item["ten_only"]) / len(three), 3
        )
        item["interval_95_percent_pp"] = [
            round(ordered[int(q * (draws - 1))], 3) for q in (0.025, 0.975)
        ]
    return {"requests": len(three), "students": len(groups), "outcomes": metrics}


def main():
    parser = argparse.ArgumentParser(
        description="Compare two arms of an authorized private paired allocator trace."
    )
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = args.trace.read_bytes()
    runs = json.loads(raw)["runs"]
    report = compare(runs[THREE]["cases"], runs[TEN]["cases"])
    for name, key in (("three", THREE), ("ten", TEN)):
        summary = runs[key]["summary"]
        for field, total in (
            ("offered", "offers_or_confirmations"),
            ("preferred_offer", "preferred_section_offers"),
            ("exact_crn", "exact_department_crn_matches"),
        ):
            counts = report["outcomes"][field]
            if counts["both"] + counts[name + "_only"] != summary[total]:
                raise ValueError("Request-level indicators disagree with the run summary")
    report["method"] = "Paired student-cluster bootstrap, 2000 draws, seed 0"
    report["scope"] = "Previously inspected Fall archive; no prospective equivalence claim"
    report["trace_sha256"] = hashlib.sha256(raw).hexdigest()
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()

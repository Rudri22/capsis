"""Summarize candidate disagreements; counts are not feasibility decisions."""
import csv
import io
import json
import math
import sys
import zipfile
from collections import Counter


def load(archive, name):
    with archive.open(name) as raw:
        return list(csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")))


with zipfile.ZipFile(sys.argv[1]) as archive:
    predictions = load(archive, "models/full34/crossfit_predictions.csv")
    inputs = load(archive, "input_data/reference34.csv")
by_id = {row["request_id"]: row for row in inputs}
if (
    len(by_id) != 930
    or len(predictions) != 930
    or {row["request_id"] for row in predictions} != set(by_id)
):
    raise ValueError("Unexpected cohort size")
joined = []
for p in predictions:
    x = by_id[p["request_id"]]
    if any(p[k] != x[k] for k in ("student", "term_code", "decision")):
        raise ValueError("Input/prediction mismatch")
    joined.append((p, x))


def classify(value):
    try:
        num = float(value)
    except (ValueError, TypeError):
        return "missing"
    if not math.isfinite(num):
        return "missing"
    return "zero" if num == 0 else "positive" if num > 0 else "negative"


groups = {
    "tree_requested_staff_alternative": [
        (p, x) for p, x in joined
        if p["tree"] == "requested section" and p["decision"] == "another section"
    ],
    "tree_requested_others_staff_alternative": [
        (p, x) for p, x in joined
        if p["tree"] == "requested section"
        and p["forest"] == p["boosting"] == p["decision"] == "another section"
    ],
}
out = {}
for name, group in groups.items():
    out[name] = {
        "requests": len(group),
        "terms": dict(Counter(p["term_code"] for p, _ in group)),
        "label_flags": dict(Counter(p["label_flagged"] for p, _ in group)),
        "values": {
            field: dict(Counter(classify(x[field]) for _, x in group))
            for field in (
                "asked_clash_minutes",
                "asked_free_seats_at_open",
                "asked_room_seats_left_at_open",
                "n_clash_free_options",
            )
        },
    }
print(json.dumps(out, indent=2))


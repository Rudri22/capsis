"""Measure elapsed turnaround from an authorized request-level decision log."""

import argparse
import csv
import json
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median


def timestamp(value):
    if not value.strip():
        return None
    stamp = datetime.fromisoformat(value.strip())
    if stamp.utcoffset() is None:
        raise ValueError("Timestamps must include UTC offsets")
    return stamp


def summarize(rows):
    seen = set()
    complete = []
    missing_received = missing_decided = reversed_order = 0
    for row in rows:
        key = row["request_id"].strip()
        if not key or key in seen:
            raise ValueError("Each row needs a distinct request_id")
        seen.add(key)
        received, decision = timestamp(row["received_at"]), timestamp(row["decided_at"])
        missing_received += received is None
        missing_decided += decision is None
        if received is None or decision is None:
            continue
        elapsed = decision - received
        if elapsed < timedelta():
            reversed_order += 1
        else:
            complete.append(elapsed.total_seconds() / 86400)
    return {
        "requests": len(seen),
        "valid_pairs": len(complete),
        "missing_received_at": missing_received,
        "missing_decided_at": missing_decided,
        "decision_before_receipt": reversed_order,
        "median_elapsed_days": round(median(complete), 3) if complete else None,
        "range_elapsed_days": [round(min(complete), 3), round(max(complete), 3)]
        if complete else None,
        "over_1_day": sum(days > 1 for days in complete),
        "over_3_days": sum(days > 3 for days in complete),
        "over_7_days": sum(days > 7 for days in complete),
        "scope": "Calendar elapsed turnaround for valid timestamp pairs, including waiting time.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.input.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"request_id", "received_at", "decided_at"} <= set(reader.fieldnames or []):
            parser.error("Expected request_id, received_at and decided_at columns")
        result = summarize(reader)
    with args.output.open("x", encoding="utf-8") as target:
        target.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()

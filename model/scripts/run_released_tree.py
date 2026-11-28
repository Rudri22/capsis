"""Score a CSV of prepared features with the released CAP-SIS decision tree."""

import argparse
import csv
import json
import math
import struct
from pathlib import Path

ARTIFACT = Path(__file__).resolve().parents[1] / "released" / "selected_tree.json"


def encoded_value(row, feature, artifact):
    column, separator, category = feature.partition("=")
    value = row[column]
    if separator:
        text = str(value).strip()
        if text in artifact["blank_category_values"]:
            text = artifact["unknown_category"]
        if category == "other":
            return float(
                text != artifact["unknown_category"]
                and text not in artifact["categorical_levels"][column]
            )
        return float(text == category)
    try:
        value = float({"True": 1, "False": 0}.get(value, value))
        return struct.unpack("f", struct.pack("f", value))[0]
    except (TypeError, ValueError, OverflowError):
        return math.nan


def recommend(row, artifact):
    index = 0
    while True:
        node = artifact["nodes"][index]
        if "recommendation" in node:
            return node["recommendation"]
        value = encoded_value(row, node["feature"], artifact)
        left = node["missing_goes_left"] if math.isnan(value) else value <= node["threshold"]
        index = node["left"] if left else node["right"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("features", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    with args.features.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        columns = reader.fieldnames or []
        missing = [name for name in artifact["input_columns"] if name not in columns]
        if missing:
            parser.error("Missing prepared columns: " + ", ".join(missing))
        with args.output.open("x", encoding="utf-8", newline="") as target:
            writer = csv.writer(target)
            writer.writerow(["input_row", "recommendation"])
            for row_number, row in enumerate(reader, 2):
                prediction = recommend(row, artifact)
                writer.writerow(
                    [row_number, "human_intervention" if prediction == "rejected" else prediction]
                )


if __name__ == "__main__":
    main()

"""Evidence, optional electives and preservation checks for proposed input 36."""

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from capsis_model.checklist_inputs import sha256
from capsis_model.graduation_need import (
    FEATURE,
    append_graduation_need,
    graduation_need_template,
)


def requests():
    return pd.DataFrame(
        {"student": ["S-synthetic"], "term_code": [202610], "course": ["EECE 490"],
         "class_level": [4], "rule_required_for_major": [0], "rule_focus_area": [1],
         "decision": ["rejected"]}, index=pd.Index(["r1"], name="request_id"),
    )


def evidence(table, value=1, **changes):
    records = graduation_need_template(table)
    values = {"value": value, "source_kind": "staff_record",
              "source_reference": "synthetic/degree-review-before-close",
              "source_as_of": "2025-05-01T08:00:00Z", "available_at": "2025-05-01T08:00:00Z",
              "prediction_cutoff": "2025-05-02T10:00:00Z",
              "cutoff_reference": "synthetic/archived-close", "verified_by": "synthetic-reviewer"}
    for name, item in (values | changes).items():
        records[name] = item
    return records


def test_e4_and_major_course_lists_do_not_supply_graduation_need():
    table = requests().assign(rule_required_for_major=1, graduating_this_academic_year=1)
    result, coverage = append_graduation_need(table)
    assert result[FEATURE].isna().all()
    assert coverage == {"accepted_records": 0, "yes": 0, "no": 0, "unknown": 1}
    pd.testing.assert_frame_equal(result[table.columns], table)


def test_an_elective_can_be_needed_to_graduate_on_time():
    table = requests()
    result, coverage = append_graduation_need(table, evidence(table, 1))
    assert result.at["r1", FEATURE] == 1
    assert coverage["yes"] == 1


def test_optional_focus_elective_keeps_preference_separate_from_graduation_need():
    table = requests()
    result, coverage = append_graduation_need(table, evidence(table, 0))
    assert result.at["r1", FEATURE] == 0
    assert result.at["r1", "rule_focus_area"] == 1
    assert result.at["r1", "class_level"] == 4
    assert coverage["no"] == 1


def test_need_does_not_depend_on_outcome_or_standing():
    first = requests()
    second = first.assign(decision="requested section", class_level=3, rule_focus_area=0)
    a, _ = append_graduation_need(first, evidence(first))
    b, _ = append_graduation_need(second, evidence(second))
    pd.testing.assert_series_equal(a[FEATURE], b[FEATURE])
    assert b.at["r1", "class_level"] == 3


@pytest.mark.parametrize("changes", [
    {"source_kind": "final_schedule"}, {"source_kind": "student_form"},
    {"available_at": "2025-05-03T08:00:00Z"},
    {"available_at": "2025-05-01 08:00:00"}, {"verified_by": ""},
    {"source_reference": ""}, {"cutoff_reference": ""}, {"student": "S-other"},
    {"course": "EECE 330"}, {"request_id": "outside"},
    {"feature": "reason_graduation"}, {"value": "nan"}, {"value": 2},
])
def test_invalid_or_postdecision_evidence_is_rejected(changes):
    table = requests()
    with pytest.raises(ValueError):
        append_graduation_need(table, evidence(table, **changes))


def test_duplicate_evidence_and_protected_term_are_rejected():
    table = requests()
    with pytest.raises(ValueError, match="duplicate"):
        append_graduation_need(table, pd.concat([evidence(table), evidence(table)]))
    with pytest.raises(ValueError, match="development"):
        append_graduation_need(table.assign(term_code=202710))
    with pytest.raises(ValueError, match="overwrite"):
        append_graduation_need(table.assign(**{FEATURE: 1}))


def exporter():
    path = Path(__file__).resolve().parents[1] / "input_review/prepare_graduation_need.py"
    spec = importlib.util.spec_from_file_location("prepare_graduation_need", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def synthetic_source(tmp_path):
    setup_path = Path(__file__).resolve().parents[1] / "input_review/training_setup.json"
    setup = json.loads(setup_path.read_text(encoding="utf-8"))
    previous = setup["input_columns"][:-1]
    source = tmp_path / "source"
    source.mkdir()
    table = pd.DataFrame({name: [0] * 930 for name in previous})
    table["major"] = "CCE"
    table["error_type"] = "capacity"
    table["student"] = [f"S-synthetic-{i % 470}" for i in range(930)]
    table["term_code"] = 202610
    table["course"] = "EECE 490"
    table["class_level"] = 4
    table["graduating_this_academic_year"] = 1
    table["label_flagged"] = False
    table["decision"] = "requested section"
    table.index = pd.Index([f"r{i}" for i in range(930)], name="request_id")
    table.to_csv(source / "working_data.csv")
    (source / "schema.json").write_text(json.dumps(
        {"input_columns": previous, "input_count": 35, "target_column": "decision"}
    ), encoding="utf-8")
    (source / "manifest.json").write_text(json.dumps(
        {"output_sha256": {name: sha256(source / name) for name in ("working_data.csv", "schema.json")}}
    ), encoding="utf-8")
    return source, setup_path


def test_export_appends_only_one_input_and_preserves_source(tmp_path):
    source, setup_path = synthetic_source(tmp_path)
    before = pd.read_csv(source / "working_data.csv", keep_default_na=False).set_index("request_id")
    out = tmp_path / "out"
    exporter().prepare(source, out, setup_path=setup_path)
    after = pd.read_csv(out / "working_data.csv", keep_default_na=False).set_index("request_id")
    pd.testing.assert_frame_equal(after[before.columns], before)
    assert after[FEATURE].eq("").all()
    schema = json.loads((out / "schema.json").read_text())
    assert len(schema["input_columns"]) == 36
    assert schema["input_columns"][-1] == FEATURE
    assert not set(schema["metadata_columns"] + ["decision"]) & set(schema["input_columns"])
    receipt = json.loads((out / "manifest.json").read_text())
    assert receipt["coverage"]["unknown"] == 930
    assert receipt["training_performed"] is False
    assert receipt["source_sha256_before"] == receipt["source_sha256_after"]
    template = pd.read_csv(out / "graduation_need_evidence_template.csv")
    assert len(template) == 930 and template.value.isna().all()
    with pytest.raises(ValueError, match="overwritten"):
        exporter().prepare(source, out, setup_path=setup_path)


def test_export_rejects_source_drift_and_template_accepts_only_explicit_facts(tmp_path):
    source, setup_path = synthetic_source(tmp_path)
    table = pd.read_csv(source / "working_data.csv").set_index("request_id").iloc[[0]]
    record_path = tmp_path / "review.csv"
    evidence(table, 1).to_csv(record_path, index=False)
    exporter().prepare(source, tmp_path / "with-evidence", record_path, setup_path=setup_path)
    receipt = json.loads((tmp_path / "with-evidence/manifest.json").read_text())
    assert receipt["coverage"] == {"accepted_records": 1, "yes": 1, "no": 0, "unknown": 929}
    with (source / "working_data.csv").open("a") as handle:
        handle.write("\n")
    with pytest.raises(ValueError, match="source changed"):
        exporter().prepare(source, tmp_path / "drift", setup_path=setup_path)

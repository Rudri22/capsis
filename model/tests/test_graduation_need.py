"""Evidence, optional electives and preservation checks for proposed input 36."""

import csv
import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from capsis_model.checklist_inputs import sha256
from capsis_model.graduation_need import (
    FEATURE,
    append_graduation_need,
    evidence_selection_coverage,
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


def cutoffs(table, **changes):
    """Independent synthetic archive, not copied from an evidence-row cutoff."""
    records = table[["term_code", "student", "course"]].reset_index(names="request_id")
    records["prediction_cutoff"] = "2025-05-02T10:00:00Z"
    records["cutoff_reference"] = "synthetic/archived-close"
    records["cutoff_verified_by"] = "synthetic-cutoff-reviewer"
    for name, value in changes.items():
        records[name] = value
    return records


def test_e4_and_major_course_lists_do_not_supply_graduation_need():
    table = requests().assign(rule_required_for_major=1, graduating_this_academic_year=1)
    result, coverage = append_graduation_need(table)
    assert result[FEATURE].isna().all()
    assert coverage == {"accepted_records": 0, "independent_cutoff_requests": 0,
                        "blocked_missing_cutoff": 0, "yes": 0, "no": 0, "unknown": 1}
    pd.testing.assert_frame_equal(result[table.columns], table)


def test_an_elective_can_be_needed_to_graduate_on_time():
    table = requests()
    result, coverage = append_graduation_need(table, evidence(table, 1), cutoffs=cutoffs(table))
    assert result.at["r1", FEATURE] == 1
    assert coverage["yes"] == 1


def test_optional_focus_elective_keeps_preference_separate_from_graduation_need():
    table = requests()
    result, coverage = append_graduation_need(table, evidence(table, 0), cutoffs=cutoffs(table))
    assert result.at["r1", FEATURE] == 0
    assert result.at["r1", "rule_focus_area"] == 1
    assert result.at["r1", "class_level"] == 4
    assert coverage["no"] == 1


def test_need_does_not_depend_on_outcome_or_standing():
    first = requests()
    second = first.assign(decision="requested section", class_level=3, rule_focus_area=0)
    a, _ = append_graduation_need(first, evidence(first), cutoffs=cutoffs(first))
    b, _ = append_graduation_need(second, evidence(second), cutoffs=cutoffs(second))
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
        append_graduation_need(table, evidence(table, **changes), cutoffs=cutoffs(table))


def test_duplicate_evidence_and_protected_term_are_rejected():
    table = requests()
    with pytest.raises(ValueError, match="duplicate"):
        append_graduation_need(table, pd.concat([evidence(table), evidence(table)]), cutoffs=cutoffs(table))
    with pytest.raises(ValueError, match="development"):
        append_graduation_need(table.assign(term_code=202710))
    with pytest.raises(ValueError, match="overwrite"):
        append_graduation_need(table.assign(**{FEATURE: 1}))


def test_evidence_cannot_establish_its_own_prediction_cutoff():
    table = requests()
    future = evidence(table, source_as_of="2030-01-01T08:00:00Z",
                      available_at="2030-01-01T08:00:00Z",
                      prediction_cutoff="2030-01-02T10:00:00Z")
    result, coverage = append_graduation_need(table, future)
    assert result[FEATURE].isna().all()
    assert coverage["accepted_records"] == 0 and coverage["blocked_missing_cutoff"] == 1
    with pytest.raises(ValueError, match="independent frozen cutoff"):
        append_graduation_need(table, future, cutoffs=cutoffs(table))


@pytest.mark.parametrize("changes", [
    {"student": "S-other"}, {"course": "EECE 330"}, {"request_id": "outside"},
    {"prediction_cutoff": "2030-01-01T00:00:00Z"}, {"prediction_cutoff": "2025-05-02 10:00:00"},
    {"cutoff_reference": ""}, {"cutoff_verified_by": ""},
])
def test_cutoffs_need_independent_identity_reference_timezone_and_term_agreement(changes):
    table = requests()
    with pytest.raises(ValueError):
        append_graduation_need(table, evidence(table), cutoffs=cutoffs(table, **changes))


def test_missing_cutoffs_stay_unknown_and_conflicting_or_duplicate_cutoffs_are_rejected():
    table = requests()
    for archive in (None, cutoffs(table, prediction_cutoff="")):
        result, coverage = append_graduation_need(table, evidence(table), cutoffs=archive)
        assert result[FEATURE].isna().all() and coverage["blocked_missing_cutoff"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        append_graduation_need(table, evidence(table), cutoffs=pd.concat([cutoffs(table), cutoffs(table)]))
    with pytest.raises(ValueError, match="conflicts"):
        append_graduation_need(table, evidence(table, cutoff_reference="self-supplied"), cutoffs=cutoffs(table))


def test_coverage_describes_selection_by_term_and_outcome_without_changing_values():
    first = requests()
    second = requests().rename(index={"r1": "r2"}).assign(decision="requested section")
    table = pd.concat([first, second])
    records = evidence(first)
    result, _ = append_graduation_need(table, records, cutoffs=cutoffs(table))
    coverage = evidence_selection_coverage(result, records)
    assert coverage["by_term"].iloc[0].requests == 2
    assert coverage["by_term"].iloc[0].accepted_values == 1
    assert coverage["by_term"].iloc[0].selection_rate == 0.5
    outcomes = coverage["by_term_and_outcome"].set_index("decision")
    assert outcomes.at["rejected", "accepted_values"] == 1
    assert outcomes.at["requested section", "unknown"] == 1
    changed, _ = append_graduation_need(table.assign(decision="another section"), records, cutoffs=cutoffs(table))
    pd.testing.assert_series_equal(changed[FEATURE], result[FEATURE])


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
    before = pd.read_csv(source / "working_data.csv", dtype=str, keep_default_na=False).set_index("request_id")
    out = tmp_path / "out"
    exporter().prepare(source, out, setup_path=setup_path)
    after = pd.read_csv(out / "working_data.csv", dtype=str, keep_default_na=False).set_index("request_id")
    pd.testing.assert_frame_equal(after[before.columns], before)
    assert after[FEATURE].eq("").all()
    schema = json.loads((out / "schema.json").read_text())
    assert len(schema["input_columns"]) == 36
    assert schema["input_columns"][-1] == FEATURE
    assert not set(schema["metadata_columns"] + ["decision"]) & set(schema["input_columns"])
    receipt = json.loads((out / "manifest.json").read_text())
    assert receipt["coverage"]["unknown"] == 930
    assert receipt["training_performed"] is False
    assert receipt["original_csv_cells_preserved"] is True
    assert receipt["source_sha256_before"] == receipt["source_sha256_after"]
    template = pd.read_csv(out / "graduation_need_evidence_template.csv")
    assert len(template) == 930 and template.value.isna().all()
    assert (out / "independent_cutoff_template.csv").exists()
    assert pd.read_csv(out / "coverage_by_term_and_outcome.csv").iloc[0].unknown == 930
    with pytest.raises(ValueError, match="overwritten"):
        exporter().prepare(source, out, setup_path=setup_path)


def test_export_rejects_source_drift_and_template_accepts_only_explicit_facts(tmp_path):
    source, setup_path = synthetic_source(tmp_path)
    table = pd.read_csv(source / "working_data.csv").set_index("request_id").iloc[[0]]
    record_path = tmp_path / "review.csv"
    evidence(table, 1).to_csv(record_path, index=False)
    cutoff_path = tmp_path / "cutoffs.csv"
    cutoffs(table).to_csv(cutoff_path, index=False)
    exporter().prepare(source, tmp_path / "with-evidence", record_path, setup_path=setup_path,
                       cutoffs=cutoff_path, cutoffs_sha256=sha256(cutoff_path))
    receipt = json.loads((tmp_path / "with-evidence/manifest.json").read_text())
    assert receipt["coverage"] == {"accepted_records": 1, "independent_cutoff_requests": 1,
                                   "blocked_missing_cutoff": 0, "yes": 1, "no": 0, "unknown": 929}
    with (source / "working_data.csv").open("a") as handle:
        handle.write("\n")
    with pytest.raises(ValueError, match="source changed"):
        exporter().prepare(source, tmp_path / "drift", setup_path=setup_path)


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def test_csv_boundary_preserves_raw_identity_and_all_original_cells(tmp_path):
    source, setup_path = synthetic_source(tmp_path)
    path = source / "working_data.csv"
    original = csv_rows(path)
    header = original[0]
    for i, row in enumerate(original[1:]):
        row[header.index("request_id")] = f"{i:04d}"
        row[header.index("student")] = f"{i % 470:04d}"
    for name, value in {"major": "NA", "n_submissions": "0002", "submit_rank": "1e+03",
                        "asked_fill_at_open": "-0.000", "error_type": 'capacity, "quoted"\nsecond line',
                        "asked_room_slack": ""}.items():
        original[1][header.index(name)] = value
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerows(original)
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["output_sha256"]["working_data.csv"] = sha256(path)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    table = pd.DataFrame([original[1]], columns=header).set_index("request_id")
    record_path, cutoff_path = tmp_path / "evidence.csv", tmp_path / "cutoffs.csv"
    evidence(table).to_csv(record_path, index=False)
    cutoffs(table).to_csv(cutoff_path, index=False)
    out = tmp_path / "lossless"
    exporter().prepare(source, out, record_path, setup_path=setup_path,
                       cutoffs=cutoff_path, cutoffs_sha256=sha256(cutoff_path))
    emitted = csv_rows(out / "working_data.csv")
    assert [row[:-1] for row in emitted] == original
    assert emitted[1][-1] == "1"
    template = csv_rows(out / "graduation_need_evidence_template.csv")
    assert template[1][template[0].index("student")] == "0000"
    assert template[1][template[0].index("request_id")] == "0000"
    assert csv_rows(path) == original


def test_cutoff_hash_is_pinned_and_evidence_file_cannot_be_its_own_archive(tmp_path):
    source, setup_path = synthetic_source(tmp_path)
    table = pd.read_csv(source / "working_data.csv", dtype=str).set_index("request_id").iloc[[0]]
    cutoff_path = tmp_path / "cutoffs.csv"
    cutoffs(table).to_csv(cutoff_path, index=False)
    for options in ({"cutoffs": cutoff_path}, {"cutoffs_sha256": sha256(cutoff_path)},
                    {"cutoffs": cutoff_path, "cutoffs_sha256": "0" * 64}):
        with pytest.raises(ValueError):
            exporter().prepare(source, tmp_path / "bad", setup_path=setup_path, **options)
    with pytest.raises(ValueError, match="separate frozen artifact"):
        exporter().prepare(source, tmp_path / "self", cutoff_path, setup_path=setup_path,
                           cutoffs=cutoff_path, cutoffs_sha256=sha256(cutoff_path))

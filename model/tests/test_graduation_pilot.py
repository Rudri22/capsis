"""Sampling, outcome blinding, independent reviews and no automatic training labels."""

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from capsis_model.checklist_inputs import sha256
from capsis_model.graduation_need import FEATURE
from capsis_model.graduation_pilot import CONTEXT, REVIEW_FIELDS, compare_reviews, make_pilot
from capsis_model.trees import ORDER


def sources():
    rows = []
    for course in ("EECE 230", "EECE 490", "EECE 798X"):
        for outcome in ORDER:
            for _ in range(3):
                number = len(rows)
                rows.append({"request_id": f"{number:04d}", "student": f"{number % 20:04d}",
                             "term_code": "202610", "course": course, "major": "CCE",
                             "class_level": "4", "label_flagged": "False", "decision": outcome,
                             "model_prediction": outcome, "staff_resolution": "APPROVED: hidden outcome"})
    table = pd.DataFrame(rows).set_index("request_id")
    programs = pd.DataFrame({"major": ["CCE", "CCE"], "course": ["EECE 230", "EECE 490"],
                             "role": ["required", "focus_area"], "area": ["", "Software Systems"]})
    return table, programs


def archive(table):
    result = table[["student", "term_code", "course"]].reset_index()
    result["prediction_cutoff"] = "2025-05-02T10:00:00Z"
    result["cutoff_reference"] = "synthetic/frozen-batch-close"
    result["cutoff_verified_by"] = "synthetic-archive-reviewer"
    return result


def complete(frame, person, *, label="", seen="no", one=False):
    result = frame.copy()
    ids = result.index[:1] if one else result.index
    fields = {"review_status": "reviewed", "reviewer_id": person,
              "reviewed_at": "2026-11-21T10:00:00+02:00", "historical_outcome_seen": seen,
              FEATURE: label, "evidence_gaps": "Remaining degree requirements unestablished"}
    if label:
        fields.update(degree_plan_reference="synthetic/degree-plan", source_kind="staff_record",
                      source_reference="synthetic/archived-advising", source_as_of="2025-05-01T08:00:00Z",
                      available_at="2025-05-01T08:00:00Z", verified_by=person, evidence_gaps="",
                      planned_graduation_term_at_cutoff="202620",
                      graduation_timeline_reference="synthetic/dated-graduation-plan",
                      degree_plan_applies_to_requested_term="yes",
                      remaining_requirement_reference="synthetic/remaining-credit-audit")
        if label == "1":
            fields.update(remaining_requirement_at_cutoff="One approved focus elective still outstanding",
                          remaining_requirement_status="outstanding", feasible_alternative_available_in_time="no",
                          requested_course_satisfies_requirement="yes",
                          alternative_details="Approved substitutes assessed; none feasible before planned graduation",
                          alternative_reference="synthetic/dated-alternative-assessment")
        else:
            fields.update(remaining_requirement_at_cutoff="Elective requirement already satisfied",
                          remaining_requirement_status="satisfied", feasible_alternative_available_in_time="not_applicable",
                          graduation_without_course_reason="requirement_already_met",
                          graduation_without_course_explanation="Degree audit establishes timely graduation without this course",
                          graduation_without_course_reference="synthetic/confirmed-graduation-audit")
    for name, value in fields.items():
        result.loc[ids, name] = value
    return result


def test_sampling_is_fixed_balanced_and_staff_packet_is_allowlisted():
    table, programs = sources()
    before = table.copy(deep=True)
    packet = make_pilot(table, programs)
    repeated = make_pilot(table.iloc[::-1], programs)
    assert len(packet["private_key"]) == 24
    assert packet["strata"].selected_cases.eq(2).all()
    assert packet["strata"].inclusion_probability.eq(2 / 3).all()
    pd.testing.assert_frame_equal(packet["reviewer_A"], repeated["reviewer_A"])
    pd.testing.assert_frame_equal(table, before)
    for name in ("reviewer_A", "reviewer_B"):
        staff = packet[name]
        assert set(staff.columns) == set(CONTEXT + REVIEW_FIELDS)
        assert not {"decision", "label_flagged", "student", "request_id", "course_group",
                    "model_prediction", "staff_resolution"} & set(staff.columns)
        assert staff[FEATURE].eq("").all() and staff.review_status.eq("pending").all()
        assert staff.prediction_cutoff.eq("").all()
        assert not staff.astype(str).apply(lambda col: col.str.contains("APPROVED: hidden outcome")).any().any()
    a = packet["reviewer_A"].set_index("case_id").sort_index()
    b = packet["reviewer_B"].set_index("case_id").sort_index()
    pd.testing.assert_frame_equal(a, b)


def test_shortfalls_are_reported_without_replacement_or_fake_cases():
    table, programs = sources()
    packet = make_pilot(table, programs, per_stratum=4)
    assert len(packet["private_key"]) == len(table) == 36
    assert packet["strata"].shortfall.sum() == 12
    assert packet["private_key"].request_id.is_unique
    assert packet["cutoff_template"].prediction_cutoff.eq("").all()


@pytest.mark.parametrize("term", [202520, 202710, 202720])
def test_unsupported_or_protected_term_is_rejected(term):
    table, programs = sources()
    with pytest.raises(ValueError):
        make_pilot(table.assign(term_code=str(term)), programs, term=term)


def test_catalogue_classification_depends_on_major_not_only_course():
    table, programs = sources()
    table["major"] = "CSE"
    programs = pd.concat([programs, pd.DataFrame({"major": ["CSE"], "course": ["EECE 490"],
                                                "role": ["required"], "area": [""]})])
    packet = make_pilot(table, programs)
    key = packet["private_key"]
    assert key.loc[key.course.eq("EECE 490"), "course_group"].eq("required_reference").all()
    assert key.loc[key.course.eq("EECE 230"), "course_group"].eq("unclassified_reference").all()


def test_unreviewed_templates_never_report_perfect_agreement():
    table, programs = sources()
    packet = make_pilot(table, programs)
    summary, coverage, queue = compare_reviews(packet["private_key"], packet["reviewer_A"], packet["reviewer_B"])
    assert summary["paired_completed"] == 0
    assert summary["agreement_including_reviewed_unknown"] is None
    assert summary["agreement_on_paired_known"] is None
    assert coverage.completed.sum() == 0 and coverage.pending.sum() == 48
    assert queue.adjudicated_value.eq("").all() and summary["training_labels_created"] == 0


def test_reviewed_unknowns_are_distinct_from_pending_and_known_coverage():
    table, programs = sources()
    packet = make_pilot(table, programs)
    summary, coverage, _ = compare_reviews(packet["private_key"], complete(packet["reviewer_A"], "A"),
                                          complete(packet["reviewer_B"], "B"))
    assert summary["paired_blind"] == 24
    assert summary["agreement_including_reviewed_unknown"] == 1.0
    assert summary["paired_known"] == 0 and summary["agreement_on_paired_known"] is None
    assert coverage.unknown_after_review.sum() == 48 and coverage.pending.sum() == 0


def test_supported_agreement_still_does_not_create_consensus_training_labels():
    table, programs = sources()
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a = complete(packet["reviewer_A"], "A", label="1")
    b = complete(packet["reviewer_B"], "B", label="1")
    summary, _, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 24 and summary["agreement_on_paired_known"] == 1.0
    assert summary["training_labels_created"] == 0 and queue.adjudicated_value.eq("").all()
    b = complete(packet["reviewer_B"], "B", label="0")
    summary, _, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["agreement_on_paired_known"] == 0
    assert queue.requires_adjudication_or_more_evidence.all()


def test_matching_yes_labels_with_timely_substitutes_and_missing_facts_are_not_known_agreement():
    """Rudy's reproducer: agreement cannot make unsupported claims factual."""
    table, programs = sources()
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a = complete(packet["reviewer_A"], "A", label="1")
    b = complete(packet["reviewer_B"], "B", label="1")
    for review in (a, b):
        review["planned_graduation_term_at_cutoff"] = ""
        review["remaining_requirement_at_cutoff"] = ""
        review["feasible_alternative_available_in_time"] = "yes"
        review["alternative_details"] = "An approved substitute fulfills the same requirement in time"
        review["alternative_reference"] = "synthetic/available-timely-substitute"
    original_a, original_b = a.copy(deep=True), b.copy(deep=True)
    summary, coverage, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_blind"] == 24 and summary["paired_known"] == 0
    assert summary["paired_substantively_eligible"] == 0
    assert summary["excluded_substantive_support"] == 24
    assert summary["agreement_on_paired_known"] is None
    assert summary["agreement_including_reviewed_unknown"] is None
    assert coverage.claimed_yes.sum() == 48 and coverage.yes.sum() == 0
    assert coverage.incomplete_or_contradictory.sum() == 48
    assert queue.requires_adjudication_or_more_evidence.all()
    assert queue.reviewer_A_support_issues.str.contains("yes_contradicted_by_timely_alternative").all()
    assert queue.reviewer_B_support_issues.str.contains("missing_or_invalid_planned_graduation_term").all()
    assert queue.reviewer_A_value.eq("1").all() and queue.adjudicated_value.eq("").all()
    pd.testing.assert_frame_equal(a, original_a)
    pd.testing.assert_frame_equal(b, original_b)


@pytest.mark.parametrize("changes", [
    {"planned_graduation_term_at_cutoff": ""},
    {"planned_graduation_term_at_cutoff": "Spring 2026"},
    {"planned_graduation_term_at_cutoff": "202520"},
    {"graduation_timeline_reference": ""}, {"degree_plan_applies_to_requested_term": "no"},
    {"remaining_requirement_at_cutoff": ""}, {"remaining_requirement_reference": ""},
    {"remaining_requirement_reference": "n/a"},
    {"remaining_requirement_status": "satisfied"}, {"degree_plan_reference": ""},
    {"requested_course_satisfies_requirement": "no"},
    {"feasible_alternative_available_in_time": "unknown"},
    {"feasible_alternative_available_in_time": "yes"},
    {"alternative_details": ""}, {"alternative_reference": ""},
    {"graduation_without_course_reason": "requirement_already_met"},
])
def test_incomplete_or_contradictory_yes_excludes_only_affected_pairs(changes):
    table, programs = sources()
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a, b = complete(packet["reviewer_A"], "A", label="1"), complete(packet["reviewer_B"], "B", label="1")
    affected_case = a.at[0, "case_id"]
    for name, value in changes.items():
        a.at[0, name] = value
    summary, _, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 23 and summary["excluded_substantive_support"] == 1
    assert summary["agreement_on_paired_known"] == 1.0
    queue = queue.set_index("case_id")
    assert queue.at[affected_case, "requires_adjudication_or_more_evidence"]
    assert queue.at[affected_case, "reviewer_A_support_issues"]


@pytest.mark.parametrize("changes", [
    {"graduation_without_course_reason": ""},
    {"graduation_without_course_reason": "optional E4 elective"},
    {"graduation_without_course_explanation": ""}, {"graduation_without_course_reference": ""},
    {"graduation_without_course_explanation": "unknown"},
    {"remaining_requirement_status": "outstanding"},
    {"feasible_alternative_available_in_time": "unknown"},
])
def test_no_needs_a_documented_consistent_basis_not_just_a_matching_label(changes):
    table, programs = sources()
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a, b = complete(packet["reviewer_A"], "A", label="0"), complete(packet["reviewer_B"], "B", label="0")
    for review in (a, b):
        for name, value in changes.items():
            review[name] = value
    summary, _, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 0 and summary["agreement_on_paired_known"] is None
    assert queue.requires_adjudication_or_more_evidence.all()


def test_no_can_be_supported_by_a_feasible_substitute_while_focus_preference_stays_separate():
    table, programs = sources()
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a, b = complete(packet["reviewer_A"], "A", label="0"), complete(packet["reviewer_B"], "B", label="0")
    for review in (a, b):
        review["remaining_requirement_status"] = "outstanding"
        review["remaining_requirement_at_cutoff"] = "One elective remains, but an approved substitute is feasible"
        review["requested_course_satisfies_requirement"] = "yes"
        review["feasible_alternative_available_in_time"] = "yes"
        review["alternative_details"] = "Approved substitute or later completion plan finishes in time"
        review["alternative_reference"] = "synthetic/substitution-plan"
        review["graduation_without_course_reason"] = "feasible_alternative"
        review["elective_matches_personal_focus"] = "yes"
    summary, coverage, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 24 and summary["agreement_on_paired_known"] == 1.0
    assert coverage.no.sum() == 48 and not queue.requires_adjudication_or_more_evidence.any()
    b["alternative_reference"] = ""
    summary, _, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 0 and queue.requires_adjudication_or_more_evidence.all()


def test_no_degree_basis_needs_an_explicit_course_mismatch_not_just_optional_focus_preference():
    table, programs = sources()
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a, b = complete(packet["reviewer_A"], "A", label="0"), complete(packet["reviewer_B"], "B", label="0")
    for review in (a, b):
        review["remaining_requirement_status"] = "not_applicable"
        review["remaining_requirement_at_cutoff"] = "Degree audit confirms this course fulfills no outstanding requirement"
        review["requested_course_satisfies_requirement"] = "no"
        review["graduation_without_course_reason"] = "not_needed_for_degree"
        review["elective_matches_personal_focus"] = "yes"
    summary, _, _ = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 24 and summary["agreement_on_paired_known"] == 1.0
    b["requested_course_satisfies_requirement"] = "yes"
    summary, _, queue = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_known"] == 0 and queue.requires_adjudication_or_more_evidence.all()


def test_known_labels_need_independent_cutoffs_and_available_archived_evidence():
    table, programs = sources()
    packet = make_pilot(table, programs)
    with pytest.raises(ValueError):
        compare_reviews(packet["private_key"], complete(packet["reviewer_A"], "A", label="1"),
                        complete(packet["reviewer_B"], "B", label="1"))
    packet = make_pilot(table, programs, cutoffs=archive(table))
    a = complete(packet["reviewer_A"], "A", label="1")
    a["available_at"] = "2025-05-03T08:00:00Z"
    with pytest.raises(ValueError, match="cutoff"):
        compare_reviews(packet["private_key"], a, complete(packet["reviewer_B"], "B", label="1"))


def test_outcome_exposure_and_same_reviewer_do_not_count_as_independent_blind_agreement():
    table, programs = sources()
    packet = make_pilot(table, programs)
    a, b = complete(packet["reviewer_A"], "A"), complete(packet["reviewer_B"], "B", seen="yes")
    summary, _, _ = compare_reviews(packet["private_key"], a, b)
    assert summary["paired_completed"] == 24 and summary["paired_blind"] == 0
    assert summary["excluded_outcome_seen"] == 24 and summary["agreement_including_reviewed_unknown"] is None
    with pytest.raises(ValueError, match="different independent"):
        compare_reviews(packet["private_key"], a, complete(packet["reviewer_B"], "A"))
    b.at[0, "course"] = "EECE 999"
    with pytest.raises(ValueError, match="context changed"):
        compare_reviews(packet["private_key"], a, b)


def command_module():
    path = Path(__file__).resolve().parents[1] / "input_review/prepare_graduation_pilot.py"
    spec = importlib.util.spec_from_file_location("prepare_graduation_pilot", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_manual_packet_and_summary_use_saved_hashes_and_preserve_source(tmp_path):
    model = Path(__file__).resolve().parents[1]
    setup = json.loads((model / "input_review/training_setup.json").read_text())
    inputs = setup["input_columns"][:35]
    source = tmp_path / "source"
    source.mkdir()
    table = pd.DataFrame({name: ["0"] * 930 for name in inputs})
    table["major"], table["course"], table["class_level"] = "CCE", "EECE 230", "4"
    table["student"] = [f"{i % 470:04d}" for i in range(930)]
    table["term_code"], table["label_flagged"] = "202610", "False"
    table["decision"] = [ORDER[i % 4] for i in range(930)]
    table.index = pd.Index([f"{i:04d}" for i in range(930)], name="request_id")
    table.to_csv(source / "working_data.csv")
    (source / "schema.json").write_text(json.dumps({"input_count": 35, "input_columns": inputs,
                                                   "target_column": "decision"}), encoding="utf-8")
    source_hashes = {name: sha256(source / name) for name in ("schema.json", "working_data.csv")}
    (source / "manifest.json").write_text(json.dumps({"output_sha256": source_hashes}), encoding="utf-8")
    out = tmp_path / "pilot"
    module = command_module()
    module.prepare(source, out)
    assert {name: sha256(source / name) for name in source_hashes} == source_hashes
    manifest = json.loads((out / "coordinator_only/manifest.json").read_text())
    assert manifest["selected_cases"] == 8 and manifest["shortfall"] == 16
    assert manifest["training_labels_created"] == 0 and manifest["training_performed"] is False
    assert "decision" not in pd.read_csv(out / "staff/reviewer_A.csv").columns
    summary_dir = tmp_path / "summary"
    module.summarize(out, out / "staff/reviewer_A.csv", out / "staff/reviewer_B.csv", summary_dir)
    summary = json.loads((summary_dir / "agreement.json").read_text())
    assert summary["paired_completed"] == 0 and summary["agreement_on_paired_known"] is None
    with pytest.raises(ValueError, match="overwritten"):
        module.prepare(source, out)
    with (out / "coordinator_only/private_key.csv").open("a") as handle:
        handle.write("\n")
    with pytest.raises(ValueError, match="key changed"):
        module.summarize(out, out / "staff/reviewer_A.csv", out / "staff/reviewer_B.csv", tmp_path / "tampered")

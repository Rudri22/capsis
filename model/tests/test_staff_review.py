"""Review sampling, source identity and evidence boundaries."""

import pandas as pd
import pytest

from capsis_model.data import TEST_TERM
from capsis_model.historical_review import historical_cohort
from capsis_model.staff_review import REVIEW_FIELDS, prepare_review, write_workbook
from capsis_model.trees import DECISIONS


@pytest.fixture
def inputs():
    actions = list(DECISIONS.values())
    rows = []
    for i in range(32):
        rows.append(
            dict(
                request_id=f"r{i}",
                student=f"s{i}",
                term_code=202620,
                course="EECE 300",
                major="CCE",
                class_raw="E3",
                error_type="capacity",
                decision=actions[i % 4],
                label_flagged=i % 7 == 0,
            )
        )
    form = pd.DataFrame(rows).set_index("request_id")
    pred = form.reset_index()
    pred["evaluation"] = "student-crossfit"
    pred["fold"] = 1
    pred["tree"] = pred.decision
    pred["forest"] = pred.decision
    pred.loc[0, "tree"] = "rejected"
    pred.loc[1, "forest"] = "rejected"
    pred.loc[2, "tree"] = "another section"
    pred["tree_rule"] = "course level 300 or above"
    pred["training_leaf_support"] = 10
    requests = form.reset_index()
    requests["requested_crn_as_submitted"] = "100"
    requests["start_time"] = "2025-01-01T09:00:00Z"
    requests["completion_time"] = "2025-01-01T09:05:00Z"
    dec = requests[["request_id", "student", "term_code", "course"]].copy()
    inverse = {v: k for k, v in DECISIONS.items()}
    dec["outcome"] = form.decision.map(inverse).to_numpy()
    dec["placed_crn"] = "100"
    dec["label_source"] = "staff_note"
    evidence = dec.rename(columns={"outcome": "department_outcome"}).copy()
    evidence["schedule_evidence"] = "partial_reconstruction_from_final"
    evidence["course_holding_evidence"] = "unknown_at_request_time"
    evidence["reconstructed_same_course_crns"] = ""
    evidence["petition_submitted"] = "False"
    options = dec[["request_id", "student", "term_code", "course"]].copy()
    options["option_id"] = "100"
    options["verified_feasibility"] = "pending_evidence"
    sections = pd.DataFrame(
        [
            dict(
                term_code=202620,
                crn="100",
                observed_courses="EECE 300",
                public_limit_needs_reconciliation="True",
            )
        ]
    )
    return [form, pred, requests, dec, evidence, options, sections]


def test_review_includes_both_models_risks_and_keeps_all_cohort_rows(inputs):
    original = inputs[0].copy(deep=True)
    packet, summary = prepare_review(*inputs, controls=4)
    assert summary["grant_reject_union"] == 2
    assert summary["tree_grant_reject_disagreements"] == 1
    assert summary["forest_grant_reject_disagreements"] == 1
    assert summary["agreement_controls"] == 4
    assert summary["first_pass_cases"] == 6
    assert summary["follow_up_cases"] == 1
    assert len(packet["Full_comparison"]) == 32
    assert set(packet["First_pass"].case_id).isdisjoint(packet["Follow_up"].case_id)
    pd.testing.assert_frame_equal(original, inputs[0])


def test_first_pass_hides_action_comparison_and_never_invents_reasons(inputs):
    packet, summary = prepare_review(*inputs, controls=4)
    first = packet["First_pass"]
    assert not set(first) & {
        "decision",
        "historical_department_action",
        "crossfit_tree_intention",
        "crossfit_forest_intention",
        "sampling_reason",
        "label_flagged",
        "request_id",
        "student",
    }
    for field in REVIEW_FIELDS:
        if field != "review_status":
            assert first[field].eq("").all()
    assert summary["completed_staff_reviews"] == summary["certified_allocations"] == 0
    assert packet["Full_comparison"].actual_course_access_effect.eq("unverified").all()
    assert packet["Course_comparison"].model_hard_violations.eq("").all()
    assert packet["Section_review"].verified_fixed_capacity.eq("").all()


@pytest.mark.parametrize("position", [1, 2, 3, 4])
def test_source_identity_mismatch_is_blocked(inputs, position):
    inputs[position].loc[0, "student"] = "wrong-student"
    with pytest.raises(ValueError, match="disagrees"):
        prepare_review(*inputs)


def test_missing_and_protected_cohorts_are_blocked(inputs):
    with pytest.raises(ValueError, match="development"):
        prepare_review(*inputs, term=TEST_TERM)
    inputs[1] = inputs[1].iloc[1:]
    with pytest.raises(ValueError, match="cohort"):
        prepare_review(*inputs)


def test_seeded_sampling_is_reproducible_and_represents_available_actions(inputs):
    first, _ = prepare_review(*inputs, controls=4, seed=0)
    second, _ = prepare_review(*inputs, controls=4, seed=0)
    pd.testing.assert_frame_equal(first["First_pass"], second["First_pass"])
    controls = first["Full_comparison"].query("sampling_reason == 'agreement_control'")
    assert set(controls.historical_department_action) == set(DECISIONS.values())


def test_spreadsheet_treats_untrusted_strings_as_text(inputs, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    inputs[2].loc[0, "error_type"] = '=HYPERLINK("https://example.invalid")'
    packet, summary = prepare_review(*inputs, controls=4)
    destination = tmp_path / "review.xlsx"
    write_workbook(packet, summary, destination)
    workbook = openpyxl.load_workbook(destination, data_only=False)
    assert workbook["Full_comparison"].max_row == 33
    formulas = [
        cell for sheet in workbook for row in sheet for cell in row if cell.data_type == "f"
    ]
    assert not formulas
    assert workbook["First_pass"].data_validations.count == 1


def test_saved_target_mode_preserves_both_label_versions_without_relabelling(inputs):
    source = inputs[3].copy(deep=True)
    inputs[0].loc["r0", "decision"] = "new section"
    inputs[1].loc[0, ["decision", "tree"]] = "new section"
    with pytest.raises(ValueError, match="source outcomes changed"):
        prepare_review(*inputs)
    tables, summary = prepare_review(
        *inputs,
        primary_models=("tree",),
        target_policy="saved_snapshot",
        controls=4,
        case_prefix="F",
    )
    row = tables["Full_comparison"].query("saved_target_differs_from_current_source").iloc[0]
    assert row.saved_evaluation_target == "new section"
    assert row.current_source_department_action == "requested section"
    assert row.sampling_reason == "saved_target_vs_current_source_difference"
    assert row.case_id in set(tables["First_pass"].case_id)
    assert "historical_department_action" not in tables["Full_comparison"]
    assert summary["saved_target_current_source_differences"] == 1
    assert summary["grant_reject_union"] == 0  # Forest-only disagreement does not set tree triage.
    assert summary["forest_grant_reject_disagreements"] > 0
    pd.testing.assert_frame_equal(source, inputs[3])


def test_historical_snapshot_does_not_invent_original_fit_inputs_or_paths(inputs):
    saved = inputs[1].copy()
    saved["fold"] = "dev-crossfit"
    inputs[3]["section_from"] = "note_crn"
    saved.loc[0, "decision"] = "new section"
    cohort, normalized = historical_cohort(saved, inputs[2], inputs[3])
    assert cohort.loc["r0", "decision"] == "new section"
    assert inputs[3].loc[0, "outcome"] == "placed_requested"
    assert normalized.training_leaf_support.isna().all()
    assert normalized.tree_rule.str.contains("unavailable").all()
    assert normalized.fold.eq("individual_fold_not_retained_in_saved_csv").all()
    saved.loc[0, "term_code"] = TEST_TERM
    with pytest.raises(ValueError, match="development"):
        historical_cohort(saved, inputs[2], inputs[3])

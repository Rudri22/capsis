"""Prepare a one-term staff evidence audit without fitting or adjudicating a model."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .data import DEV_TERMS
from .data_audit import SOURCES
from .safe_training import load_form_table
from .trees import DECISIONS

REVIEW_FIELDS = (
    "review_status",
    "reviewer",
    "reviewed_at",
    "prediction_cutoff_reference",
    "request_kind_verified",
    "existing_holdings_at_cutoff",
    "holdings_evidence_reference",
    "eligibility_status",
    "approved_exception_reference",
    "documented_priority_reference",
    "schedule_status",
    "schedule_evidence_reference",
    "capacity_budget_evidence_reference",
    "authorized_opening_reference",
    "staff_reason_code",
    "staff_reason_evidence_reference",
    "independent_recommendation",
    "verified_feasible_crns",
    "evidence_gaps",
    "review_notes",
)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked_manifest(folder):
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    before = manifest.get("source_sha256_before", manifest.get("input_sha256_before"))
    after = manifest.get("source_sha256_after", manifest.get("input_sha256_after"))
    if not before or before != after:
        raise ValueError("Source audit manifest is missing or records changed inputs")
    for name, expected in manifest["output_sha256"].items():
        if Path(name).name != name or digest(folder / name) != expected:
            raise ValueError("Audited output checksum mismatch")
    return manifest, before


def _indexed(frame, name):
    if (
        frame.request_id.isna().any()
        or frame.request_id.eq("").any()
        or not frame.request_id.is_unique
    ):
        raise ValueError(f"{name}: duplicate or missing request identities")
    return frame.set_index("request_id", drop=False)


def _control_sample(frame, count, seed):
    """Include each available historical action before filling the seeded sample."""
    if count < 0:
        raise ValueError("Control count must be nonnegative")
    if not count or frame.empty:
        return frame.iloc[:0]
    shuffled = frame.sample(frac=1, random_state=seed)
    first = shuffled.groupby("decision", sort=False, group_keys=False).head(1)
    if len(first) > count:
        first = first.iloc[:count]
    remaining = shuffled.loc[~shuffled.index.isin(first.index)]
    return pd.concat([first, remaining.head(max(0, count - len(first)))])


def prepare_review(
    form,
    predictions,
    requests,
    decisions,
    evidence,
    options,
    sections,
    *,
    term=202620,
    controls=20,
    seed=0,
    primary_models=("tree", "forest"),
    target_policy="current_source",
    case_prefix="A",
):
    """Keep the full frozen cohort; select review cases without changing any label."""
    if term not in DEV_TERMS:
        raise ValueError("Staff audit is restricted to a declared development term")
    if not primary_models or not set(primary_models) <= {"tree", "forest"}:
        raise ValueError("Choose recorded tree/forest predictions for audit triage")
    if target_policy not in {"current_source", "saved_snapshot"}:
        raise ValueError("Unknown audit target policy")
    cross = predictions.loc[predictions.evaluation.eq("student-crossfit")].copy()
    cross = _indexed(cross, "Crossfit")
    cohort = form.loc[form.term_code.eq(term)].copy()
    if cohort.empty:
        raise ValueError("No frozen cohort for the selected term")
    if set(cross.loc[cross.term_code.eq(term)].index) != set(cohort.index):
        raise ValueError("Prediction cohort differs from the frozen form cohort")
    cross = cross.loc[cohort.index].copy()
    req, dec, ev = [
        _indexed(f, n)
        for f, n in [(requests, "Requests"), (decisions, "Decisions"), (evidence, "Evidence")]
    ]
    for name, frame in [
        ("Predictions", cross),
        ("Requests", req),
        ("Decisions", dec),
        ("Evidence", ev),
    ]:
        if not cohort.index.isin(frame.index).all():
            raise ValueError(f"{name}: missing cohort request")
        for column in ("term_code", "student", "course"):
            if not frame.loc[cohort.index, column].astype(str).equals(cohort[column].astype(str)):
                raise ValueError(f"{name}: {column} disagrees with the frozen request")
    if not cross.decision.equals(cohort.decision):
        raise ValueError("Historical prediction targets changed")
    current_action = dec.loc[cohort.index, "outcome"].map(DECISIONS)
    target_difference = current_action.ne(cohort.decision)
    if target_policy == "current_source" and target_difference.any():
        raise ValueError("Historical source outcomes changed")
    if not ev.loc[cohort.index, "department_outcome"].equals(dec.loc[cohort.index, "outcome"]):
        raise ValueError("Audit outcome does not match the recorded source")
    for model in ("tree", "forest"):
        if not cross[model].isin(DECISIONS.values()).all():
            raise ValueError("Unknown classifier action")

    ids = np.random.default_rng(seed).permutation(sorted(cohort.index))
    case = pd.Series(
        {rid: f"{case_prefix}{term}-{number:03d}" for number, rid in enumerate(ids, 1)}
    )
    cross["case_id"] = case.reindex(cross.index)
    binary_tree = cross.decision.eq("rejected") != cross.tree.eq("rejected")
    binary_forest = cross.decision.eq("rejected") != cross.forest.eq("rejected")
    binary_primary = pd.Series(False, index=cross.index)
    action_difference = pd.Series(False, index=cross.index)
    for model in primary_models:
        binary_primary |= cross.decision.eq("rejected") != cross[model].eq("rejected")
        action_difference |= cross[model].ne(cross.decision)
    agreement = ~action_difference & ~target_difference
    control_ids = _control_sample(cross.loc[agreement], controls, seed).index
    cross["sampling_reason"] = np.select(
        [binary_primary, target_difference, action_difference, cross.index.isin(control_ids)],
        [
            "grant_reject_disagreement_primary_model",
            "saved_target_vs_current_source_difference",
            "other_action_disagreement",
            "agreement_control",
        ],
        default="full_cohort_not_selected_for_initial_review",
    )
    cross["review_batch"] = np.select(
        [binary_primary | target_difference | cross.index.isin(control_ids), action_difference],
        ["first_pass", "follow_up"],
        default="cohort_reference",
    )
    selected = cross.review_batch.ne("cohort_reference")
    factual = pd.DataFrame({"case_id": cross.case_id, "term_code": term})
    for column in [
        "course",
        "major",
        "class_raw",
        "error_type",
        "requested_crn_as_submitted",
        "start_time",
        "completion_time",
    ]:
        factual[column] = req.loc[cohort.index, column] if column in req else ""
    for column in [
        "schedule_evidence",
        "course_holding_evidence",
        "reconstructed_same_course_crns",
        "petition_submitted",
    ]:
        factual[column] = ev.loc[cohort.index, column] if column in ev else "unknown"
    for field in REVIEW_FIELDS:
        factual[field] = "pending_staff_review" if field == "review_status" else ""
    first_pass = factual.loc[cross.review_batch.eq("first_pass")].sample(frac=1, random_state=seed)
    follow_up = factual.loc[selected & cross.review_batch.ne("first_pass")].sample(
        frac=1, random_state=seed
    )
    full = factual.copy()
    full[
        "saved_evaluation_target"
        if target_policy == "saved_snapshot"
        else "historical_department_action"
    ] = cross.decision
    full["current_source_department_action"] = current_action.fillna("unresolved_in_current_source")
    full["current_source_outcome_raw"] = dec.loc[cohort.index, "outcome"]
    full["saved_target_differs_from_current_source"] = target_difference
    full["historical_crn_recorded_unverified"] = dec.loc[cohort.index, "placed_crn"]
    full["historical_label_source"] = dec.loc[cohort.index, "label_source"]
    full["label_flagged"] = cohort.label_flagged
    full["crossfit_tree_intention"] = cross.tree
    full["crossfit_forest_intention"] = cross.forest
    full["crossfit_tree_rule"] = cross.tree_rule
    full["training_leaf_support"] = cross.training_leaf_support
    full["sampling_reason"] = cross.sampling_reason
    full["review_batch"] = cross.review_batch
    full["actual_course_access_effect"] = "unverified"
    full["model_exact_crn"] = ""
    full["allocation_comparison_status"] = "pending_verified_request_time_inputs"
    forward = predictions.loc[
        predictions.evaluation.eq("forward-term") & predictions.term_code.eq(term)
    ]
    if not forward.empty:
        forward = _indexed(forward, "Forward")
        if set(forward.index) != set(cohort.index) or not forward.loc[cohort.index].decision.equals(
            cohort.decision
        ):
            raise ValueError("Forward prediction cohort or targets differ")
        full["forward_tree_intention"] = forward.loc[cohort.index, "tree"]
        full["forward_forest_intention"] = forward.loc[cohort.index, "forest"]
        full["forward_tree_rule"] = forward.loc[cohort.index, "tree_rule"]
    mapping = pd.DataFrame(
        {
            "case_id": case.reindex(cohort.index),
            "request_id": cohort.index,
            "student": cohort.student,
            "term_code": term,
            "course": cohort.course,
        }
    )
    mapping["source_reference"] = mapping.request_id.map(
        lambda rid: f"requests.csv; decisions.csv; request_evidence.csv; request_id={rid}"
    )
    outside = req.loc[
        req.term_code.astype(str).eq(str(term)) & ~req.index.isin(cohort.index)
    ].copy()
    outside = outside[
        [
            c
            for c in [
                "request_id",
                "student",
                "term_code",
                "course",
                "staff_added",
                "n_submissions",
                "start_time",
                "completion_time",
            ]
            if c in outside
        ]
    ]
    outside["recorded_outcome"] = outside.request_id.map(dec.outcome)
    outside["scope_status"] = "outside_frozen_classifier_cohort_requires_reconciliation"
    outside["absence_from_classifier_is_not_a_rejection"] = True
    candidate = options.loc[options.request_id.isin(cohort.index)].copy()
    if set(candidate.request_id) != set(cohort.index):
        raise ValueError("Candidate evidence does not cover every cohort request")
    for col in ["term_code", "student", "course"]:
        if not candidate[col].astype(str).equals(candidate.request_id.map(cohort[col]).astype(str)):
            raise ValueError("Candidate evidence disagrees with its request identity")
    candidate["case_id"] = candidate.request_id.map(case)
    candidate = candidate.drop(columns=["request_id", "student"])
    candidate["staff_feasibility_verdict"] = "pending"
    candidate["evidence_reference"] = ""
    candidate["historical_presence_does_not_authorize_opening"] = True
    inventory = sections.loc[sections.term_code.astype(str).eq(str(term))].copy()
    if inventory.empty or inventory.duplicated(["term_code", "crn"]).any():
        raise ValueError("Missing or duplicated term section inventory")
    for column in [
        "verified_offered_at_cutoff",
        "cutoff_evidence_reference",
        "verified_fixed_capacity",
        "verified_starting_enrollment",
        "all_mandatory_meetings_reference",
        "shared_room_resources_reference",
        "verified_course_extra_seat_budget",
        "approved_concrete_opening_reference",
        "reviewer",
    ]:
        inventory[column] = ""
    course_rows = []
    for course, part in full.groupby("course"):
        row = {
            "term_code": term,
            "course": course,
            "evaluated_requests": len(part),
            "request_case_ids": " | ".join(part.case_id),
            "comparison_status": "pending_staff_and_request_time_evidence",
            "solver_status": "not_run",
        }
        for plan in ["department", "model"]:
            for field in [
                "new_course_access",
                "retained_registrations",
                "successful_transfers",
                "balance_gap_pp",
                "balance_dispersion",
                "requested_section_pct",
                "alternative_section_pct",
                "hard_violations",
                "exact_crn_assignments",
                "fixed_capacity_reference",
            ]:
                row[f"{plan}_{field}"] = ""
        course_rows.append(row)
    summary = {
        "term": term,
        "audit_status": "prepared_not_staff_adjudicated",
        "primary_models": list(primary_models),
        "target_policy": target_policy,
        "saved_target_current_source_differences": int(target_difference.sum()),
        "evaluated_requests": len(cohort),
        "students": int(cohort.student.nunique()),
        "courses": int(cohort.course.nunique()),
        "source_term_requests": int(requests.term_code.astype(str).eq(str(term)).sum()),
        "outside_frozen_classifier_cohort": int(requests.term_code.astype(str).eq(str(term)).sum())
        - len(cohort),
        "tree_grant_reject_disagreements": int(binary_tree.sum()),
        "forest_grant_reject_disagreements": int(binary_forest.sum()),
        "grant_reject_union": int(binary_primary.sum()),
        "other_action_disagreements": int((action_difference & ~binary_primary).sum()),
        "agreement_controls": len(control_ids),
        "first_pass_cases": len(first_pass),
        "follow_up_cases": len(follow_up),
        "all_selected_review_cases": int(selected.sum()),
        "unselected_joint_agreements": int((agreement & ~cross.index.isin(control_ids)).sum()),
        "label_flagged": int(cohort.label_flagged.sum()),
        "candidate_observations": len(candidate),
        "observed_section_inventory_rows": len(inventory),
        "public_limit_conflicts": int(
            inventory.public_limit_needs_reconciliation.astype(str).str.lower().eq("true").sum()
        ),
        "request_schedule_evidence": factual.schedule_evidence.value_counts().to_dict(),
        "completed_staff_reviews": 0,
        "certified_allocations": 0,
        "seed": seed,
        "control_sampling": "seeded agreement sample for primary model(s) and both label versions; one per available action then random fill",
        "selection_reason": "Latest development semester; selection is for evidence audit, not favorable performance"
        if term == max(DEV_TERMS)
        else "Explicit development semester; selection is for evidence audit, not favorable performance",
        "limitations": [
            "The scope is the frozen prediction cohort, not every original semester request",
            "Triage uses retrospective crossfit intentions; separate forward intentions are included where available",
            "Selected review cases are enriched for disagreement and are not an unbiased performance sample",
            "The first-pass worksheet hides action comparisons; staff may recognize cases, so this is not a certified blinded study",
            "All observed source facts remain uncertified at the request-time cutoff until staff supply evidence",
            "Historical labels stay unchanged; adjudication must be a separate versioned record",
        ],
    }
    return {
        "First_pass": first_pass.reset_index(drop=True),
        "Follow_up": follow_up.reset_index(drop=True),
        "Full_comparison": full.reset_index(drop=True),
        "Source_mapping": mapping.reset_index(drop=True),
        "Outside_cohort": outside.reset_index(drop=True),
        "Candidate_evidence": candidate.reset_index(drop=True),
        "Section_review": inventory.reset_index(drop=True),
        "Course_comparison": pd.DataFrame(course_rows),
    }, summary


def write_workbook(tables, summary, path):
    """Write literal source strings and editable annotations; never execute source formulas."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    workbook = Workbook()
    overview = workbook.active
    overview.title = "Start_here"
    instructions = [
        ("CAP-SIS staff evidence audit", "PRIVATE - authorized departmental review only"),
        ("Status", "Prepared; staff adjudication and real allocation comparison are pending"),
        (
            "1. First_pass",
            "Review facts and record your independent reason before opening Full_comparison",
        ),
        (
            "2. Evidence",
            "Use Source_mapping to locate original records; reconstructing final schedules does not verify request-time facts",
        ),
        ("3. Follow_up", "Review remaining action disagreements after the first-pass batch"),
        (
            "4. Full_comparison",
            "Compare the saved target, current source action and model intentions after your first assessment; keep target versions separate",
        ),
        (
            "5. Sections/candidates",
            "Confirm offered inventory, all meetings, resources, fixed capacities and approved budgets; unknown is not zero",
        ),
        (
            "6. Course_comparison",
            "Keep allocation metrics blank until exact CRN plans and shared inputs are verified",
        ),
        (
            "Outcome preservation",
            "Historical actions are observations; record any adjudication separately with reviewer, date and evidence",
        ),
        (
            "Triage versus forecasting",
            "Crossfit rows are retrospective case selection; forward columns preserve earlier-term training. Neither proves an allocation is feasible",
        ),
        (
            "Sampling",
            "Disagreements are deliberately oversampled; do not report this review sample's accuracy as population performance",
        ),
        (
            "Outside_cohort",
            "Reconcile these original requests before a full-semester allocation comparison; absence from classifier evaluation is not a rejection",
        ),
        (
            "Visible review columns",
            "First_pass and Follow_up show the main questions; unhide columns for the full evidence checklist. The source facts are not certified request-time snapshots",
        ),
    ] + [(key, str(value)) for key, value in summary.items() if isinstance(value, (str, int))]
    for row in instructions:
        overview.append(row)
    for name, frame in tables.items():
        ws = workbook.create_sheet(name)
        ws.append(list(frame.columns))
        for values in frame.itertuples(index=False, name=None):
            ws.append([None if pd.isna(v) else v for v in values])
        ws.freeze_panes = "C2"
        ws.auto_filter.ref = ws.dimensions
        if "review_status" in frame:
            col = frame.columns.get_loc("review_status") + 1
            validator = DataValidation(
                type="list",
                formula1='"pending_staff_review,needs_more_evidence,reviewed_with_evidence"',
            )
            validator.error = "Choose a listed status; evidence references are still required."
            validator.showErrorMessage = True
            ws.add_data_validation(validator)
            validator.add(
                f"{ws.cell(1, col).column_letter}2:{ws.cell(1, col).column_letter}{len(frame) + 1}"
            )
        if name in ("First_pass", "Follow_up"):
            visible = {
                "case_id",
                "course",
                "major",
                "class_raw",
                "error_type",
                "requested_crn_as_submitted",
                "review_status",
                "reviewer",
                "request_kind_verified",
                "staff_reason_code",
                "staff_reason_evidence_reference",
                "independent_recommendation",
                "evidence_gaps",
                "review_notes",
            }
            for col, title in enumerate(frame.columns, 1):
                if title not in visible:
                    ws.column_dimensions[ws.cell(1, col).column_letter].hidden = True
    for ws in workbook:
        for row in ws:
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if cell.row == 1:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = PatternFill("solid", fgColor="14324B")
        for column in ws.columns:
            title = str(column[0].value)
            ws.column_dimensions[column[0].column_letter].width = min(48, max(18, len(title) * 0.9))
        for row in range(2, ws.max_row + 1):
            ws.row_dimensions[row].height = 44 if ws.title != "Start_here" else 48
    overview.column_dimensions["A"].width = 32
    overview.column_dimensions["B"].width = 100
    workbook.save(path)


def run_review(
    clean, schedules, resis, evidence_dir, prediction_dir, out, *, term=202620, controls=20, seed=0
):
    roots = {"clean": Path(clean), "schedules": Path(schedules), "resis": Path(resis)}
    output = Path(out)
    if output.exists() or any(
        output.resolve() == p.resolve() or p.resolve() in output.resolve().parents
        for p in roots.values()
    ):
        raise ValueError("Choose a fresh review output outside the source directories")
    if term not in DEV_TERMS:
        raise ValueError("Staff audit requires a development term")
    audit, expected = checked_manifest(evidence_dir)
    fitted, fit_inputs = checked_manifest(prediction_dir)
    source_paths = {
        name: roots[group] / filename
        for group, names in SOURCES.items()
        for name, filename in names.items()
    }

    def hashes():
        return {name: digest(path) for name, path in source_paths.items()}

    before = hashes()
    if before != expected or any(
        fit_inputs[name + ".csv"] != expected[name] for name in ("requests", "decisions")
    ):
        raise ValueError("Current sources, evidence audit and fitted study do not match")
    code_before = digest(__file__)
    form, _ = load_form_table(clean)

    def read(folder, name):
        return pd.read_csv(Path(folder) / name, dtype=str, keep_default_na=False)

    predictions = pd.read_csv(Path(prediction_dir) / "predictions.csv")
    request = read(clean, "requests.csv")
    decision = read(clean, "decisions.csv")
    tables, summary = prepare_review(
        form,
        predictions,
        request,
        decision,
        read(evidence_dir, "request_evidence.csv"),
        read(evidence_dir, "option_evidence.csv"),
        read(evidence_dir, "section_inventory.csv"),
        term=term,
        controls=controls,
        seed=seed,
    )
    if before != hashes() or code_before != digest(__file__):
        raise ValueError("Sources or review code changed while preparing the packet")
    output.mkdir(parents=True)
    for name, frame in tables.items():
        frame.to_csv(output / (name + ".csv"), index=False)
    write_workbook(tables, summary, output / f"CAPSIS_Staff_Audit_{term}.xlsx")
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "source_sha256_before": before,
        "source_sha256_after": hashes(),
        "audit_manifest_sha256": digest(Path(evidence_dir) / "manifest.json"),
        "prediction_manifest_sha256": digest(Path(prediction_dir) / "manifest.json"),
        "prediction_code_sha256": fitted["code_sha256"],
        "review_code_sha256": code_before,
        "outputs_sha256": {p.name: digest(p) for p in output.iterdir() if p.is_file()},
        "scope": "Staff review preparation only; no fitting, relabelling, certified CRNs or staff adjudication performed",
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return summary

"""Summarize a completed improvement study without publishing private rows."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix

MODEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODEL))

from improve_model import assert_comparable, verified_manifest  # noqa: E402

from capsis_model import trees  # noqa: E402
from capsis_model.form_features import PROFILES, add_context  # noqa: E402
from capsis_model.model_experiment import matrix_metrics  # noqa: E402
from capsis_model.safe_training import fold_plan, load_form_table  # noqa: E402


def summaries(result):
    """Pool each disjoint crossfit once; keep individual forward terms separate."""
    grouped = {}
    for key, evaluation in result["evaluations"].items():
        name = key if key.startswith("forward-term:") else key.split(":")[0]
        for model, values in evaluation["models"].items():
            grouped.setdefault((name, model), []).append(np.asarray(values["confusion"]))
    return [
        {"evaluation": name, "model": model, **matrix_metrics(sum(matrices))}
        for (name, model), matrices in grouped.items()
    ]


def paired_student_interval(first, second, first_model, second_model, *, repetitions=5000):
    """Conditional paired accuracy difference; resample whole students, not requests."""
    a, b = first.set_index("request_id"), second.set_index("request_id")
    if not a.index.is_unique or not b.index.is_unique or set(a.index) != set(b.index):
        raise ValueError("Paired uncertainty needs one matching row per request")
    b = b.loc[a.index]
    if not a[["decision", "student"]].equals(b[["decision", "student"]]):
        raise ValueError("Paired uncertainty targets or students differ")
    values = (
        pd.DataFrame(
            {
                "student": a.student,
                "delta": b[second_model].eq(b.decision).astype(int)
                - a[first_model].eq(a.decision).astype(int),
                "n": 1,
            }
        )
        .groupby("student")
        .agg({"delta": "sum", "n": "sum"})
    )
    samples = np.random.default_rng(20261119).integers(
        0, len(values), size=(repetitions, len(values))
    )
    delta = 100 * values.delta.to_numpy()[samples].sum(1) / values.n.to_numpy()[samples].sum(1)
    return {
        "requests": len(a),
        "students": len(values),
        "delta_accuracy_pp": float(100 * values.delta.sum() / values.n.sum()),
        "conditional_95pct_student_bootstrap_pp": np.quantile(delta, [0.025, 0.975]).tolist(),
        "repetitions": repetitions,
        "limitation": "Fixed out-of-fold predictions; no model refitting, course/term clustering or search uncertainty included",
    }


def table(headers, rows):
    return "\n".join(
        [
            "| " + " | ".join(headers) + " |",
            "|" + "|".join(["---"] * len(headers)) + "|",
            *["| " + " | ".join(map(str, row)) + " |" for row in rows],
        ]
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True)
    parser.add_argument("--clean", required=True)
    parser.add_argument("--public-out", required=True)
    args = parser.parse_args()
    root, public = Path(args.study), Path(args.public_out)
    if public.exists():
        parser.error("Aggregate report must have a fresh destination")
    index = json.loads((root / "study_index.json").read_text())
    baseline = Path(index["baseline"])
    _, expected = verified_manifest(baseline)
    frozen_sources = {
        "requests.csv": "24013865aad69180b67b7123bd7c5d929b080853fbef515b300686b2ee050d2b",
        "decisions.csv": "941d312a51519fa32f1320f09a48dbdcf317d114d9b3acbc61865e1f4660f050",
    }
    if expected != frozen_sources:
        parser.error(
            "This narrative describes the frozen 19 November sources; revise it for new data"
        )
    records, frames, raw, manifests = [], {}, {}, {}
    for run in index["runs"]:
        name, folder = run["name"], Path(run["path"])
        manifest, inputs = verified_manifest(folder)
        if inputs != expected:
            raise ValueError("Study sources differ")
        result = json.loads((folder / "results.json").read_text())
        records += [{"run": name, **row} for row in summaries(result)]
        frames[name] = pd.read_csv(folder / "predictions.csv")
        raw[name], manifests[name] = result, manifest
    assert_comparable(baseline, root / "nested_seed0", nested=True)
    table_form, _ = load_form_table(args.clean)
    current_hashes = {
        name: hashlib.sha256((Path(args.clean) / name).read_bytes()).hexdigest()
        for name in expected
    }
    if current_hashes != expected:
        raise ValueError("Analysis inputs differ from the fitted sources")
    form = add_context(table_form)
    cross = frames["nested_seed0"].query("evaluation == 'student-crossfit'").copy()
    if not cross.request_id.is_unique or set(cross.request_id) != set(form.index):
        raise ValueError("Nested crossfit is not the frozen one-row-per-request cohort")
    checks = []
    for left, right, model in [
        ("form-only", "form-course", "tree"),
        ("form-only", "form-course", "forest"),
        ("form-only", "nested_seed0", "tree"),
        ("form-only", "nested_seed0", "forest"),
    ]:
        a = frames[left].query("evaluation == 'student-crossfit'")
        b = frames[right].query("evaluation == 'student-crossfit'")
        checks.append(
            {
                "before": left,
                "after": right,
                "model": model,
                **paired_student_interval(a, b, model, model),
            }
        )
    shift = []
    for name, term, train, valid, purged in fold_plan(form, 0):
        if name != "forward-term":
            continue
        encoder = trees.Encoder().fit(train, list(PROFILES["form-course"]))
        shift.append(
            {
                "term": term,
                "training_requests": len(train),
                "validation_requests": len(valid),
                "purged_training_requests": purged,
                "unseen_course_requests": int(
                    (~valid.requested_course_form.isin(train.requested_course_form)).sum()
                ),
                "rare_or_unseen_course_requests": int(
                    encoder.transform(valid)["requested_course_form=other"].sum()
                ),
                "training_action_counts": train.decision.value_counts().to_dict(),
                "validation_action_counts": valid.decision.value_counts().to_dict(),
            }
        )
    label_sensitivity = []
    for run in ["form-only", "form-course", "nested_seed0", "nested_unflagged_train"]:
        frame = frames[run].query("evaluation == 'student-crossfit'").set_index("request_id")
        frame["label_flagged"] = form.label_flagged.reindex(frame.index)
        for subset, mask in [
            ("all", np.ones(len(frame), dtype=bool)),
            ("unflagged", ~frame.label_flagged),
            ("flagged", frame.label_flagged),
        ]:
            for model in [m for m in ["tree", "forest", "boosting"] if m in frame]:
                part = frame.loc[mask]
                if len(part):
                    label_sensitivity.append(
                        {
                            "run": run,
                            "subset": subset,
                            "model": model,
                            **matrix_metrics(
                                confusion_matrix(part.decision, part[model], labels=trees.ORDER)
                            ),
                        }
                    )
    disagreements = {}
    for model in ["tree", "forest", "boosting"]:
        disagreements[model] = {
            "different_action": int(cross[model].ne(cross.decision).sum()),
            "grant_intention_against_historical_rejection": int(
                (cross.decision.eq("rejected") & cross[model].ne("rejected")).sum()
            ),
            "denial_intention_against_historical_positive_action": int(
                (cross.decision.ne("rejected") & cross[model].eq("rejected")).sum()
            ),
            "different_positive_action": int(
                (
                    cross.decision.ne("rejected")
                    & cross[model].ne("rejected")
                    & cross[model].ne(cross.decision)
                ).sum()
            ),
        }
    # Private per-course action diagnostics: missing allocation facts are blank, not zero.
    course_rows = []
    for (term, course), part in cross.groupby(["term_code", "course"]):
        row = {
            "term": term,
            "course": course,
            "evaluated_requests": len(part),
            "historical_positive_action_count": int(part.decision.ne("rejected").sum()),
            "model_positive_action_intention_count": int(part.tree.ne("rejected").sum()),
            "action_agreement_pct": float(100 * part.decision.eq(part.tree).mean()),
            "unknown_evidence_count": len(part),
            "solver_status": "not_run_insufficient_verified_evidence",
            "completed_objectives": "none",
            "human_review_required": True,
        }
        for field in [
            "historical_course_access_count",
            "model_course_access_count",
            "historical_course_access_pct",
            "model_course_access_pct",
            "historical_newly_granted_count",
            "model_newly_granted_count",
            "historical_retained_course_count",
            "model_retained_course_count",
            "historical_balance_gap_pp",
            "model_balance_gap_pp",
            "balance_change_pp",
            "common_granted_cohort_size",
            "historical_hard_violation_count",
            "model_hard_violation_count",
            "historical_section_fill_rates",
            "model_section_fill_rates",
        ]:
            row[field] = None
        for model, label in [("historical", "decision"), ("model", "tree")]:
            for action, prefix in [
                ("requested section", "requested_section"),
                ("another section", "alternative_section"),
                ("new section", "new_section"),
                ("rejected", "rejection"),
            ]:
                row[f"{model}_{prefix}_action_pct"] = float(100 * part[label].eq(action).mean())
        course_rows.append(row)
    pd.DataFrame(course_rows).to_csv(root / "course_action_diagnostics.csv", index=False)
    cases = pd.read_csv(root / "nested_seed0/human_review_cases.csv")
    cases["department_reason"] = ""
    for field in [
        "request_time_evidence_reference",
        "existing_course_holding",
        "approved_exception_reference",
        "verified_feasible_CRNs",
        "staff_reason_reference",
        "human_adjudication",
        "reviewer",
    ]:
        cases[field] = ""
    cases.to_csv(root / "staff_review_template.csv", index=False)
    report = {
        "status": "development diagnosis; allocation-plan selection pending",
        "protocol_commit": "96b9ffa9144a8bc0b50bb625e7d186852db7d035",
        "source_sha256": expected,
        "cohort": {
            "requests": len(form),
            "students": int(form.student.nunique()),
            "flagged": int(form.label_flagged.sum()),
            "unflagged": int((~form.label_flagged).sum()),
            "class_order": trees.ORDER,
        },
        "term_class_counts": [
            {"term": int(t), **part.decision.value_counts().to_dict()}
            for t, part in form.groupby("term_code")
        ],
        "metrics": records,
        "paired_accuracy_intervals": checks,
        "forward_feature_shift": shift,
        "label_sensitivity": label_sensitivity,
        "disagreement_intentions": disagreements,
        "selected_development_tree": raw["nested_seed0"]["refit"]["setting"],
        "outer_selected_settings": {
            name: {k: v["setting"] for k, v in result["evaluations"].items()}
            for name, result in raw.items()
            if name.startswith("nested") or name == "course_transfer"
        },
        "run_manifests": manifests,
        "review_case_counts": cases.review_priority.value_counts().sort_index().to_dict(),
        "limitations": [
            "202710 was not scored; previously inspected data cannot be a new blind test",
            "Crossfit mixes development semesters; forward terms and course transfer are separate diagnostics",
            "Master-form editing history is not certified",
            "267 uncertain labels are retained and sensitivity reported; not verified ground truth",
            "Classifier action probabilities are weighted leaf scores, not calibrated feasibility or CRN probabilities",
            "Real access, section balance, joint feasibility and superiority over department remain unverified",
        ],
    }
    public.mkdir(parents=True)
    (public / "results.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    flat = [
        {k: v for k, v in row.items() if k not in ("recall", "precision", "confusion")}
        for row in records
    ]
    pd.DataFrame(flat).to_csv(public / "metrics.csv", index=False)

    def metric(run, evaluation, model):
        return next(
            r
            for r in records
            if r["run"] == run and r["evaluation"] == evaluation and r["model"] == model
        )

    def f(value):
        return f"{value:.1f}"

    lines = [
        "# CAP-SIS development results - 20 November 2026 meeting",
        "",
        "We reproduced the guarded baseline and ran the predeclared feature and nested-selection study. Course identity helps distinguish historical action types in student-grouped crossfit. Forward-term performance does not establish a deployment improvement. Real allocation comparison remains pending verified request-time evidence.",
        "",
        "## What changed",
        "",
        "The original outcomes, private source files and cohort were preserved: 881 labelled requests from 453 students across 202520, 202610 and 202620. The earlier reconstructed 68.3% result used 930 requests and different inputs; it is not an apples-to-apples baseline for this study. The current three-field baseline was reproduced with identical predictions before comparison.",
        "",
        "Four fixed profiles compare raw class wording, normalized class, course-code context, and requested-course identity. Normalization alone did not improve measured performance. Course identity supplied the main crossfit signal; it may capture semester-specific departmental patterns rather than stable policy.",
        "",
        "## Feature comparisons: fixed original settings",
        "",
        "All rows below use the same 881 student-grouped out-of-fold requests. Accuracy is exact historical action agreement. Balanced accuracy averages recall across the four actions; macro F1 gives the four actions equal weight when combining precision and recall.",
        "",
        table(
            ["Profile", "Tree accuracy", "Tree macro F1", "Forest accuracy", "Forest macro F1"],
            [
                [
                    profile,
                    *[
                        f(metric(profile, "student-crossfit", model)[key])
                        for model in ["tree", "forest"]
                        for key in ["accuracy", "macro_f1"]
                    ],
                ]
                for profile in PROFILES
            ],
        ),
        "",
        "## Nested selection: report the procedure, not its best fold",
        "",
        "Within every outer training partition, 360 declared combinations were screened using inner student-grouped four-class macro F1. Encoders, category cutoffs and weights were fitted only to each inner training partition. Reference models used the profile and weighting selected inside that outer training set. Forest and boosting keep their original fixed estimator settings; the new-section action threshold applies only to the decision tree.",
        "",
        table(
            [
                "Model",
                "Baseline accuracy",
                "Nested accuracy",
                "Baseline balanced accuracy",
                "Nested balanced accuracy",
                "Nested macro F1",
            ],
            [
                [
                    model,
                    f(metric("form-only", "student-crossfit", model)["accuracy"]),
                    f(metric("nested_seed0", "student-crossfit", model)["accuracy"]),
                    f(metric("form-only", "student-crossfit", model)["balanced_accuracy"]),
                    f(metric("nested_seed0", "student-crossfit", model)["balanced_accuracy"]),
                    f(metric("nested_seed0", "student-crossfit", model)["macro_f1"]),
                ]
                for model in ["majority", "tree", "forest", "boosting"]
            ],
        ),
        "",
        "The development refit selected form-course, maximum depth 6, minimum leaf 5, mild class weighting, and a 0.70 new-section bar. This refit has no independent performance score: the reported nested scores belong to the selection procedure, whose parameters can differ between folds. It is an experimental classifier configuration, not a selected allocation plan.",
        "",
        table(
            [
                "Action",
                "Support",
                "Nested tree recall",
                "Nested tree precision",
                "Nested forest recall",
                "Nested forest precision",
            ],
            [
                [
                    action,
                    int(form.decision.eq(action).sum()),
                    *[
                        f(metric("nested_seed0", "student-crossfit", model)[kind][action])
                        for model in ["tree", "forest"]
                        for kind in ["recall", "precision"]
                    ],
                ]
                for action in trees.ORDER
            ],
        ),
        "",
        "## Forward semesters: the important negative result",
        "",
        "For each target semester, training includes earlier semesters only and purges all target-semester students from training. These are development diagnostics, not fresh blind tests. Do not combine them with crossfit into a larger headline sample.",
        "",
        table(
            [
                "Target term",
                "Requests",
                "Majority accuracy",
                "Baseline tree",
                "Nested tree",
                "Baseline forest",
                "Nested forest",
            ],
            [
                [
                    str(term),
                    metric("nested_seed0", f"forward-term:{term}", "tree")["requests"],
                    f(metric("nested_seed0", f"forward-term:{term}", "majority")["accuracy"]),
                    *[
                        f(metric(run, f"forward-term:{term}", model)["accuracy"])
                        for model in ["tree", "forest"]
                        for run in ["form-only", "nested_seed0"]
                    ],
                ]
                for term in [202610, 202620]
            ],
        ),
        "",
        "The first forward split leaves only 111 training requests after purging 57 repeated-student requests. Of 460 validation requests, 270 requests involve unseen courses and 442 map to the encoder's rare/unseen course category. In the second forward split, 193 of 253 map to that category. These are request counts, not distinct course counts. Those counts refer to the form-course diagnostic even where nested selection chooses form-context.",
        "",
        "In the first forward split, the seed-0 nested tree predicts 'another section' for 451 of 460 requests and rejects 9. Its inner-selected balanced weights and two-split tree are unstable outside the earlier semester. Seeds 7 and 42 do not rescue a consistent forward advantage. This is a reason to keep the classifier experimental, not to search for a more flattering seed.",
        "",
        "The newest development term contains 25 of the 30 rejection labels. The older data therefore provide very few rejection examples for a chronological prediction task. This measured shift limits what current form-only inputs can support; it does not establish the department's underlying reasons.",
        "",
        "## Sensitivity and uncertainty",
        "",
        table(
            [
                "Check",
                "Crossfit tree accuracy",
                "Crossfit tree macro F1",
                "Forward 202610 accuracy",
                "Forward 202620 accuracy",
            ],
            [
                [
                    run,
                    *[
                        f(metric(run, "student-crossfit", "tree")[key])
                        for key in ["accuracy", "macro_f1"]
                    ],
                    *[
                        f(metric(run, f"forward-term:{term}", "tree")["accuracy"])
                        for term in [202610, 202620]
                    ],
                ]
                for run in [
                    "nested_seed0",
                    "nested_seed7",
                    "nested_seed42",
                    "nested_unflagged_train",
                ]
            ],
        ),
        "",
        "There are 267 flagged labels and 614 unflagged labels. The flagged-training sensitivity removes flagged rows only from training; every original validation row, including all rejections, remains scored. The full aggregate JSON also gives unflagged and flagged scoring subsets. These are sensitivity analyses, not permission to erase inconvenient outcomes.",
        "",
        table(
            ["Comparison", "Accuracy change (pp)", "Conditional 95% interval (pp)"],
            [
                [
                    c["model"] + ": " + c["before"] + " to " + c["after"],
                    f(c["delta_accuracy_pp"]),
                    " to ".join(f(x) for x in c["conditional_95pct_student_bootstrap_pp"]),
                ]
                for c in checks
            ],
        ),
        "",
        "Intervals resample 453 whole students 5,000 times on matched fixed out-of-fold predictions. They do not refit models or account for course/semester clustering, exploratory comparisons or the entire training/search uncertainty. They cannot be read as a deployment guarantee.",
        "",
        table(
            ["Unseen-course diagnostic", "Requests", "Accuracy", "Balanced accuracy", "Macro F1"],
            [
                [
                    model,
                    metric("course_transfer", "course-transfer", model)["requests"],
                    *[
                        f(metric("course_transfer", "course-transfer", model)[key])
                        for key in ["accuracy", "balanced_accuracy", "macro_f1"]
                    ],
                ]
                for model in ["majority", "tree"]
            ],
        ),
        "",
        "Course-transfer evaluation holds out complete courses and purges validation students from training. It is deliberately harder than within-course recognition. Each request is scored once in this separate diagnostic; it is not pooled with other evaluations.",
        "",
        "## Model reasons versus department reasons",
        "",
        "Private review files preserve the out-of-fold tree path and training-leaf support for each case. Rules use language such as 'reported class E3 or above', not unexplained 2.5/7.5 thresholds. The tree's weighted leaf scores express a learned association with historical actions; they do not prove eligibility, capacity or a causal reason. Staff rationale requires a dated rule, case note or approved exception rather than inference from the outcome alone.",
        "",
        table(
            [
                "Nested classifier",
                "Different actions",
                "Grant intentions against historical rejection",
                "Denial intentions against historical positive action",
                "Different positive actions",
            ],
            [
                [
                    model,
                    *[
                        d[k]
                        for k in [
                            "different_action",
                            "grant_intention_against_historical_rejection",
                            "denial_intention_against_historical_positive_action",
                            "different_positive_action",
                        ]
                    ],
                ]
                for model, d in disagreements.items()
            ],
        ),
        "",
        "These counts are action intentions. A historical section-change rejection may leave the student already holding the course. They must not be presented as additional students served or better departmental decisions. Private staff_review_template.csv prioritizes grant/reject disagreements and includes 20 sampled agreement controls, with blank fields for evidence-backed staff rationale and adjudication.",
        "",
        "## Rudy's allocation-policy requirements",
        "",
        "PR 55's opt-in research policy remains the synthetic objective-behavior result: 10 new course accommodations in both plans, legacy final enrollments 30/20 with a 25 pp gap versus research 25/25 with a 0 pp gap. Its zero-tolerance course balance locks and unchanged legacy website default are preserved. That example does not establish real-world superiority.",
        "",
        "The separate request-time evidence audit found 87 public-limit conflicts, 76 timetable conflicts, 171 possible existing-course holdings and 116 petitions without approval evidence. Reconstructed final schedules do not certify original request-time availability. No real allocation was certified by that audit.",
        "",
        "Exact CRN allocations, actual new/retained course access, section fill rates, per-course gap/dispersion, shared-resource violations and solver objectives are still pending the required evidence. Private course_action_diagnostics.csv includes every evaluated term/course group, keeps its action denominators explicit, and leaves allocation-quality fields blank. Unknown violation counts are not zero.",
        "",
        "## Step-by-step improvement plan",
        "",
        "1. Present this completed development study, including its forward failures and label uncertainty. Keep the three-field baseline as the reproducible reference; do not promote a classifier solely on the 68.9% ablation number.",
        "2. Ask the department for dated registrations/moves, offered sections and all mandatory meetings, fixed usable capacities and per-course budgets, applicable restrictions/approved exceptions, recorded priorities and authorized concrete new-section proposals. Confirm the original form-export editing history.",
        "3. Review the prioritized cases with staff. Record the actual decision reason, existing holdings and evidence references. Preserve historical outcomes; put any human-adjudicated target in a separate versioned column.",
        "4. Add only features that would be available for the same request at prediction time. Freeze their provenance and missingness rules before the next bounded development experiment. More verified terms are preferable to repeatedly tuning the same tiny older semester.",
        "5. Connect out-of-sample action scores to all verified feasible candidates through the canonical allocator. A low score must not prune valid course access. Keep priorities before balance, the jointly feasible per-course gap/dispersion locks at zero tolerance, then requested-section preference and score tie-breaking.",
        "6. Compare complete department/model plans per course on identical starting enrollments, offered inventory and capacities. Report gains and losses in real course access, balance, requested/alternative assignments, feasibility unknowns and solver status. Plan-level model selection stays pending until these exist.",
        "7. After the development design is fixed, evaluate once on a genuinely untouched future cohort. The already-inspected 202710 term cannot become a new blind test.",
        "",
        "## What Karen can say to the professor",
        "",
        "> We reproduced our baseline and tested a bounded set of improvements without using the excluded final semester. Course information improved historical action recognition, and the nested forest reference reached 67.5% accuracy with 63.0% balanced accuracy. The stricter chronological checks did not improve, so we identified semester shift and missing request-time evidence as the next bottlenecks. Our allocation-policy correction is tested synthetically; we still need verified departmental snapshots before claiming better real allocations.",
        "",
        "## Reproducibility",
        "",
        "The experiment protocol was committed before fitting at 96b9ffa9144a8bc0b50bb625e7d186852db7d035 (draft PR 57, stacked on PR 56). Exact fitted code bytes, input/output hashes, package versions, configurations and private fold membership are recorded in each run manifest. Aggregate results.json contains only public summaries and hashes; private predictions, review cases and per-course diagnostics stay in ignored outputs.",
        "",
        "No source input bytes or historical labels were changed. The code guards known future-data, group-overlap, preprocessing and post-decision-source leakage mechanisms; the uncertified master-form history remains an explicit limitation. No live semester, website default, offer, merge or deployment was changed.",
    ]
    (public / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Aggregate report: {public / 'report.md'}")
    print(f"Private review cases: {len(cases)}; course groups: {len(course_rows)}")


if __name__ == "__main__":
    main()

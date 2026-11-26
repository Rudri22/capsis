"""Command line: python -m capsis_model evaluate --clean <clean dir> --out <results dir> [--final]"""

import argparse

from .evaluate import run
from .optimizer import OptimizerConfig
from .report import write_report
from .seats import dev_seat_cap, load_resis


def main():
    p = argparse.ArgumentParser(prog="capsis_model")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser(
        "evaluate",
        help="baseline vs model on the development folds (and the test term with --final)",
    )
    e.add_argument("--clean", required=True, help="folder with the capsis_data clean/*.csv tables")
    e.add_argument(
        "--out",
        required=True,
        help="results folder (metrics.json, predictions.csv, report.md, charts)",
    )
    e.add_argument(
        "--final",
        action="store_true",
        help="also evaluate the LOCKED test term (Spring 2025-26). Run once, after all choices are frozen.",
    )
    e.add_argument("--weighting", default="none", choices=["none", "sqrt-class", "class"])
    e.add_argument("--allow-reconstructed-inputs", action="store_true",
                   help="explicit historical experiment; does not certify leakage-free inputs")
    e.add_argument("--allow-unknown-timing", action="store_true",
                   help="permissive historical simulation only; unknown placements remain pending")
    e.add_argument(
        "--resis",
        help="folder with the Resis section inventory (sections.csv, meetings.csv): adds shared-room "
        "seat limits and sets --max-added-seats from the development terms",
    )
    e.add_argument(
        "--max-added-seats",
        type=int,
        help="per section; default 8, or the development-term cap with --resis",
    )
    e.add_argument(
        "--baseline-catalogue",
        action="store_true",
        help="the rules baseline also uses the catalogue rules, so every model has the same information",
    )
    e.add_argument(
        "--features",
        default="full",
        choices=["full", "transfer"],
        help="feature set for both gradient-boosting models; transfer drops term-specific columns",
    )
    e.add_argument(
        "--catalogue-features",
        action="store_true",
        help="add the 11 catalogue-rule features (standing, prerequisites, program fit) to both "
        "gradient-boosting models",
    )
    e.add_argument(
        "--new-sections",
        default="none",
        choices=["none", "previous", "actual"],
        help="budget of courses that may get a new section per term: previous = last term's count "
        "(known in advance); actual = this term's count (reference only)",
    )
    e.add_argument(
        "--policy",
        action="store_true",
        help="decide with the department policy: reject ineligible requests, prefer seats and "
        "schedule changes, suggest other electives, new sections last; writes actions.csv",
    )
    e.add_argument(
        "--policy-lean",
        type=float,
        default=1.0,
        help="how strongly --policy follows the department's rules: 0 ignores them, 1 default, "
        "2 twice as strongly; the learned model decides the rest",
    )
    e.add_argument("--seed", type=int, default=0, help="random seed for the models and the bootstrap")
    e.add_argument(
        "--schedules",
        help="folder with the request-time schedule copies (python -m capsis_data.request_time): "
        "adds two schedule columns to the GB + graph features and recomputes clashes from them",
    )
    e.add_argument(
        "--department",
        action="store_true",
        help="with --resis: the rest of the department's request-time data for every learned model "
        "(seats at form opening, earlier overrides, form fields, last term's course totals)",
    )
    e.add_argument(
        "--keep-opened-sections",
        action="store_true",
        help="keep sections staff opened after the form as listed options (leaks the new-section "
        "decision; only to reproduce runs before 8 November 2026)",
    )
    tr = sub.add_parser(
        "trees",
        help="decision tree, random forest and gradient boosting on one row per request "
        "(development terms only)",
    )
    tr.add_argument("--clean", required=True, help="folder with the capsis_data clean/*.csv tables")
    tr.add_argument("--out", required=True, help="results folder (report.md, tree_rules.txt, ...)")
    tr.add_argument("--input-policy", choices=["form-only", "historical"], default="form-only",
                    help="default: master-form answers only; historical explicitly permits reconstructed inputs")
    tr.add_argument("--preflight-only", action="store_true",
                    help="form-only: validate inputs and folds without fitting any model")
    tr.add_argument("--resis", help="Resis exports folder (needed for --department)")
    tr.add_argument("--schedules", help="request-time schedule copies (python -m capsis_data.request_time)")
    tr.add_argument("--department", action="store_true",
                    help="with --resis: seats at form opening, earlier overrides, form fields, "
                    "last term's totals")
    tr.add_argument("--depths", default="2,3,4,5", help="tree depths to choose from, e.g. 2,3,4,5")
    tr.add_argument("--min-leaf", type=int, default=5,
                    help="fewest requests in a leaf (5, decision 63)")
    tr.add_argument("--weighting", default="none", choices=["none", "mild", "balanced"],
                    help="training weights for the rarer decisions: mild = halfway to balanced")
    tr.add_argument("--seed", type=int, default=0)
    tr.add_argument("--not-placed-as-rejected", action="store_true",
                    help="trial: count the 'not placed' requests (no decision, course not in the "
                    "final schedule) as rejected")
    tr.add_argument("--quick", action="store_true",
                    help="the decision tree only (no forest, boosting, season comparison or input "
                    "importance): about a minute, for trying changes")
    tr.add_argument("--group-by", default="student", choices=["student", "course"],
                    help="k-fold groups: each student's (default) or each course's requests stay "
                    "on one side; by course, the tree cannot score by recognizing a course")
    tr.add_argument("--drop", default="",
                    help="extra inputs to leave out for this run, comma-separated, e.g. "
                    "course_level,is_lab")
    tr.add_argument("--train-without-flagged", action="store_true",
                    help="leave the doubtful (flagged) labels out of training; still scored")
    tr.add_argument("--new-section-bar", type=float, default=0.7,
                    help="recommend 'new section' only when at least this share of the leaf got one "
                    "(0.7, decision 67); 0 = the plain most common decision")
    tr.add_argument("--final", action="store_true",
                    help="the ONE-TIME test: train on every development term, test once on the "
                    "locked term; writes final_report.md (refuses an existing final result)")
    tr.add_argument("--three-decisions", action="store_true",
                    help="leave out the few rejected requests: predict requested / another / new "
                    "section only")
    ap = sub.add_parser("allocation-plan", help="experimental allocation from explicit fact snapshots")
    ap.add_argument("--facts", required=True, help="JSON snapshot; unknown evidence is refused")
    ap.add_argument("--out", required=True, help="fresh output directory (private results and manifest)")
    ap.add_argument("--objective-policy", choices=["legacy", "course_access"], default="course_access")
    ap.add_argument("--balance-tolerance-pp", type=float, default=0,
                    help="department policy in percentage points; keep zero for the initial experiment")
    ap.add_argument("--time-limit", type=float, default=60, help="shared solver time limit in seconds")
    audit = sub.add_parser("audit-data", help="audit private historical evidence without rewriting source data")
    audit.add_argument("--clean", required=True)
    audit.add_argument("--schedules", required=True)
    audit.add_argument("--resis", required=True)
    audit.add_argument("--out", required=True, help="fresh private output directory")
    a = p.parse_args()
    if a.cmd == "audit-data":
        from .data_audit import run_audit

        try:
            summary = run_audit(a.clean, a.schedules, a.resis, a.out)
        except (OSError, ValueError, KeyError) as exc:
            p.error(str(exc))
        print(f"Audited {summary['requests']} requests and {summary['section_inventory_union']} sections")
        print(f"report: {a.out}/report.md")
        return
    if a.cmd == "allocation-plan":
        from .allocation import AllocationError
        from .allocation_plan import AllocationConfig, run_snapshot

        try:
            result = run_snapshot(a.facts, a.out, AllocationConfig(
                objective_policy=a.objective_policy,
                balance_tolerance_pp=a.balance_tolerance_pp, time_limit=a.time_limit,
            ))
        except (AllocationError, KeyError, TypeError, ValueError) as exc:
            p.error(str(exc))
        print(f"{result['interpretation']}: {result['new_course_access_count']} new course accommodations")
        print(f"results: {a.out}/results.json")
        return
    if a.cmd == "trees":
        if a.input_policy == "form-only":
            from .safe_training import run_form_only

            if (a.department or a.resis or a.schedules or a.final or a.not_placed_as_rejected
                    or a.three_decisions or a.drop or a.group_by != "student"):
                p.error("Form-only training refuses reconstructed/department inputs, final evaluation, "
                        "label rewriting and feature/group overrides. Remove those flags. "
                        "--input-policy historical is a separate unverified reconstruction experiment.")
            try:
                result = run_form_only(
                    a.clean, a.out, depths=tuple(int(d) for d in a.depths.split(",")),
                    leaf=a.min_leaf, weighting=a.weighting, seed=a.seed,
                    new_section_bar=a.new_section_bar, quick=a.quick,
                    train_without_flagged=a.train_without_flagged,
                    preflight_only=a.preflight_only,
                )
            except (ValueError, KeyError, OSError) as exc:
                p.error(str(exc))
            print(f"Form-only: {result['preflight']['labelled_requests']} labelled development requests")
            print(f"report: {a.out}/report.md")
            return
        if a.preflight_only:
            p.error("--preflight-only requires the form-only input policy")
        from . import trees as trees_module
        from .data import DEV_TERMS, TEST_TERM
        from .trees import final_test, load_frame, request_table, summary
        from .trees import run as run_trees

        trees_module.NEW_SECTION_BAR = a.new_section_bar if a.new_section_bar > 0 else None
        terms = list(DEV_TERMS) + ([TEST_TERM] if a.final else [])
        frame, decisions = load_frame(a.clean, a.resis, a.schedules, a.department,
                                      not_placed_as_rejected=a.not_placed_as_rejected, terms=terms)
        table = request_table(frame, decisions, terms)
        drop = [c.strip() for c in a.drop.split(",") if c.strip()]
        unknown = [c for c in drop if c not in table.columns]
        if unknown:
            raise SystemExit(f"--drop: no such input {unknown}")
        table = table.drop(columns=drop)
        if a.three_decisions:
            table = table[table["decision"] != "rejected"]
        if a.final:
            res = final_test(table, a.out, depths=tuple(int(d) for d in a.depths.split(",")),
                             leaf=a.min_leaf, seed=a.seed, quick=a.quick,
                             config={"schedules": a.schedules is not None,
                                     "department": a.department, "extra_dropped": drop,
                                     "three_decisions": a.three_decisions},
                             weighting=a.weighting, train_without_flagged=a.train_without_flagged,
                             group_by=a.group_by)
            t = res["models"]["tree"]
            g = res["models"]["majority"]
            print(f"FINAL TREE  accuracy {t['accuracy']:.1f}%  balanced {t['balanced_accuracy']:.1f}%  "
                  f"kappa {t['kappa']:.2f}  | guess {g['accuracy']:.1f}%  | "
                  f"{t['requests']} test requests")
            print(f"report: {a.out}/final_report.md")
            return
        res = run_trees(table, a.out, depths=tuple(int(d) for d in a.depths.split(",")),
                        leaf=a.min_leaf, weighting=a.weighting, seed=a.seed,
                        config={"schedules": a.schedules is not None, "department": a.department,
                                "not_placed_as_rejected": a.not_placed_as_rejected,
                                "extra_dropped": drop, "three_decisions": a.three_decisions},
                        group_by=a.group_by, quick=a.quick,
                        train_without_flagged=a.train_without_flagged)
        print(summary(res))
        print(f"report: {a.out}/report.md")
        return
    if a.cmd == "evaluate":
        if not a.allow_reconstructed_inputs:
            p.error("This historical evaluation uses unverified reconstructed/post-decision inputs. "
                    "Use trees --input-policy form-only for the guarded rerun, or explicitly "
                    "acknowledge a historical experiment with --allow-reconstructed-inputs.")
        cap = a.max_added_seats
        if cap is None:
            cap = dev_seat_cap(load_resis(a.resis)[0]) if a.resis else 8
        run(
            a.clean,
            a.out,
            include_final=a.final,
            cfg=OptimizerConfig(max_added_seats=cap, allow_unknown_timing=a.allow_unknown_timing),
            seed=a.seed,
            weighting=a.weighting,
            resis_dir=a.resis,
            baseline_catalogue=a.baseline_catalogue,
            feature_set=a.features,
            catalogue_features=a.catalogue_features,
            new_sections=a.new_sections,
            policy=a.policy,
            policy_lean=a.policy_lean,
            schedules_dir=a.schedules,
            department=a.department,
            keep_opened_sections=a.keep_opened_sections,
        )
        print(f"report: {write_report(a.out)}")


if __name__ == "__main__":
    main()

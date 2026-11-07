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
    e.add_argument(
        "--gnn",
        help="also evaluate the GNN on the same feature columns as gb_graph: path to weights "
        "pretrained on synthetic data (python -m src.gnn synthetic), or 'scratch'",
    )
    e.add_argument("--seed", type=int, default=0, help="random seed for the models and the bootstrap")
    e.add_argument(
        "--ensemble",
        action="store_true",
        help="with --gnn: also evaluate gb_gnn, GB + graph and a 3-seed GNN averaged 50/50",
    )
    e.add_argument(
        "--models",
        help="comma-separated subset to run, e.g. gb_graph,gnn (default: all)",
    )
    e.add_argument(
        "--gnn-inputs",
        default="full",
        choices=["full", "no-graph"],
        help="with --gnn: full = the same columns as gb_graph; no-graph = plain GB's columns, without "
        "the hand-made graph features, so the GNN must learn them from the graph (use --gnn scratch)",
    )
    e.add_argument(
        "--schedules",
        help="folder with the request-time schedule copies (python -m capsis_data.request_time): "
        "adds two schedule columns to GB + graph features and registered-section edges to the GNN",
    )
    e.add_argument(
        "--department",
        action="store_true",
        help="with --resis: the rest of the department's request-time data for every learned model "
        "(seats at form opening, earlier overrides, form fields, last term's course totals)",
    )
    a = p.parse_args()
    if a.cmd == "evaluate":
        cap = a.max_added_seats
        if cap is None:
            cap = dev_seat_cap(load_resis(a.resis)[0]) if a.resis else 8
        run(
            a.clean,
            a.out,
            include_final=a.final,
            cfg=OptimizerConfig(max_added_seats=cap),
            seed=a.seed,
            weighting=a.weighting,
            resis_dir=a.resis,
            baseline_catalogue=a.baseline_catalogue,
            feature_set=a.features,
            catalogue_features=a.catalogue_features,
            new_sections=a.new_sections,
            policy=a.policy,
            policy_lean=a.policy_lean,
            gnn=a.gnn,
            models=tuple(a.models.split(",")) if a.models else None,
            ensemble=a.ensemble,
            gnn_inputs=a.gnn_inputs,
            schedules_dir=a.schedules,
            department=a.department,
        )
        print(f"report: {write_report(a.out)}")


if __name__ == "__main__":
    main()

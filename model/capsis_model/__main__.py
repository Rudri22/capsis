"""Command line: python -m capsis_model evaluate --clean <clean dir> --out <results dir> [--final]"""

import argparse

from .evaluate import run
from .optimizer import OptimizerConfig
from .report import write_report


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
    e.add_argument("--max-added-seats", type=int, default=8)
    e.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    if a.cmd == "evaluate":
        run(
            a.clean,
            a.out,
            include_final=a.final,
            cfg=OptimizerConfig(max_added_seats=a.max_added_seats),
            seed=a.seed,
            weighting=a.weighting,
        )
        print(f"report: {write_report(a.out)}")


if __name__ == "__main__":
    main()

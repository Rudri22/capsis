"""Prepare the one-term staff audit recommended in PR 57; no model fitting."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capsis_model.staff_review import run_review  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["clean", "schedules", "resis", "evidence", "predictions", "out"]:
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--term", type=int, default=202620)
    parser.add_argument("--controls", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    try:
        summary = run_review(
            args.clean,
            args.schedules,
            args.resis,
            args.evidence,
            args.predictions,
            args.out,
            term=args.term,
            controls=args.controls,
            seed=args.seed,
        )
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    print(
        f"Prepared {summary['first_pass_cases']} first-pass and {summary['follow_up_cases']} follow-up cases; full cohort {summary['evaluated_requests']}."
    )
    print(f"Workbook: {Path(args.out) / ('CAPSIS_Staff_Audit_' + str(args.term) + '.xlsx')}")
    print("Staff adjudication and verified allocation comparisons remain pending.")


if __name__ == "__main__":
    main()

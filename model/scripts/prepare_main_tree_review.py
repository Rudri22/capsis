"""Prepare the original 68.3% full-feature tree's audit from saved predictions."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from capsis_model.historical_review import run_historical_review  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ["clean", "schedules", "resis", "evidence", "saved-run", "out"]:
        parser.add_argument("--" + arg, required=True)
    parser.add_argument("--term", type=int, default=202620)
    parser.add_argument("--controls", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    try:
        result = run_historical_review(
            args.clean,
            args.schedules,
            args.resis,
            args.evidence,
            args.saved_run,
            args.out,
            term=args.term,
            controls=args.controls,
            seed=args.seed,
        )
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    print(
        f"Primary audit: original tree, {result['original_development_requests']} saved crossfit requests, {result['original_tree_crossfit_accuracy']:.1f}% recorded accuracy."
    )
    print(
        f"Selected term: {result['evaluated_requests']} requests; {result['first_pass_cases']} first-pass and {result['follow_up_cases']} follow-up cases."
    )
    print(
        f"Saved-target/current-source differences: {result['saved_target_current_source_differences']} in this term; {result['all_terms_saved_target_current_source_differences']} across development."
    )
    print("Saved predictions preserved; no retraining, label replacement or certified allocations.")


if __name__ == "__main__":
    main()

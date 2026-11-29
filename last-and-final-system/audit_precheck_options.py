"""Count PR #53 check outcomes for a prepared Fall replay, without allocating."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True, help='Existing local run_fall_replay_from_branch output')
    args = p.parse_args()
    project = ROOT/'last-and-final-system'
    sys.path[:0] = [str(project), str(project/'pr53/web'), str(project/'replay_model'), str(ROOT/'model')]
    from feasibility_stage import create_checker
    run = args.run.resolve()
    checker = create_checker(run/'sources/clean', confirmed_fall_dir=run/'last_final')
    original = checker.request
    cache = {}
    def request(request_id):
        if request_id not in cache:
            cache[request_id] = original(request_id)
        return cache[request_id]
    checker.request = request
    frame = pd.read_pickle(run/'features/fall_option_frame.pkl')
    options = frame[~frame.is_new_section_option.astype(bool)][['request_id','option_id']].drop_duplicates()
    counts = Counter()
    for row in options.itertuples(index=False):
        checks = checker.check(str(row.request_id), str(row.option_id), stop_on_fail=False)
        counts['options'] += 1
        counts['hard_failed_options'] += any(check.status == 'FAIL' for check in checks)
        counts['options_with_warnings'] += any(check.status == 'WARN' for check in checks)
        for check in checks:
            counts[f'{check.rule}_{check.status}'] += 1
    print(json.dumps(dict(counts), indent=2))


if __name__ == '__main__':
    main()


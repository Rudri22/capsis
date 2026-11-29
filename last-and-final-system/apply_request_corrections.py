"""Stage corrected request data without changing the original source records."""
import argparse
import shutil
from pathlib import Path

import pandas as pd


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source_clean', type=Path)
    parser.add_argument('destination_clean', type=Path)
    parser.add_argument('--corrections', type=Path, default=Path(__file__).resolve().parent.parent / 'last_final_data' / 'other data' / 'request corrections.csv')
    args = parser.parse_args()
    src, dst = args.source_clean.resolve(), args.destination_clean.resolve()
    if not src.is_dir() or src == dst or dst.exists():
        raise ValueError('Source must exist and destination must be a new, different directory')
    requests = pd.read_csv(src / 'requests.csv', dtype=str, keep_default_na=False)
    corrections = pd.read_csv(args.corrections, dtype=str, keep_default_na=False)
    if not requests.request_id.is_unique or corrections.duplicated(['request_id','field']).any():
        raise ValueError('Request IDs and correction fields must be unique')
    for change in corrections.to_dict('records'):
        mask = requests.request_id.eq(change['request_id'])
        if mask.sum() != 1 or change['field'] != 'requested_crn':
            raise ValueError('Unknown request or unsupported correction')
        row = requests.loc[mask].iloc[0]
        if row.term_code != change['term_code'] or row.course != change['course'] or row[change['field']] != change['original_value']:
            raise ValueError('Source request does not match the approved correction')
        if change['corrected_value']:
            raise ValueError('This correction must not invent an intended lecture section')
        requests.loc[mask, change['field']] = change['corrected_value']
        # Keep the unmodified submitted text in requested_crn_raw for provenance.
    shutil.copytree(src, dst)
    requests.to_csv(dst / 'requests.csv', index=False)
    print(f'Applied {len(corrections)} verified correction(s); raw submission preserved.')


if __name__ == '__main__':
    main()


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
        if change['corrected_value'] and (not change['corrected_value'].isdigit() or len(change['corrected_value']) != 5):
            raise ValueError('A corrected CRN must be a five-digit section number')
        if change['corrected_value']:
            sections = pd.read_csv(src / 'sections.csv', dtype=str, keep_default_na=False)
            valid = sections.term_code.eq(change['term_code']) & sections.course.eq(change['course']) & sections.crn.eq(change['corrected_value'])
            if not valid.any():
                raise ValueError('Corrected CRN is not a section of the requested course and term')
        requests.loc[mask, change['field']] = change['corrected_value']
        # Keep the unmodified submitted text in requested_crn_raw for provenance.
    shutil.copytree(src, dst)
    requests.to_csv(dst / 'requests.csv', index=False)
    (dst / 'REBUILD_REQUIRED.txt').write_text(
        'Request data changed. Rebuild options, model inputs, and decision categories before evaluation; '
        'the original options and decisions in this copy are stale. Preserve original source records.\n',
        encoding='utf-8')
    print(f'Applied {len(corrections)} verified correction(s); raw submission preserved; rebuild required.')


if __name__ == '__main__':
    main()


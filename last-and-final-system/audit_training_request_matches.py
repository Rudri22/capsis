"""Audit training-request matching using only organized branch data.

This is a development diagnostic for the comparison of input versions. Raw
student IDs are used in memory and are never printed or exported.
"""
import argparse
import json
import sys
import tempfile
import zipfile
from dataclasses import replace
from pathlib import Path

import pandas as pd
from audit_branch_inputs import inspect_branch

ROOT = Path(__file__).resolve().parent.parent


def audit(root):
    root = Path(root).resolve()
    _, mapping = inspect_branch(root)
    sys.path.insert(0, str(root/'pipeline'))
    from capsis_data.build import build_requests
    from capsis_data.terms import TERMS
    target = pd.read_csv(root/'last_final_data/34 input clean data.csv', dtype=str, keep_default_na=False)
    report = {}
    with tempfile.TemporaryDirectory(prefix='capsis-training-audit-') as temp, zipfile.ZipFile(root/'last_final_data/real department data.zip') as archive:
        for term in ('202520', '202610', '202620'):
            folder = Path(temp)/term
            folder.mkdir()
            names = [n for n in archive.namelist() if n.startswith(term+'/') and 'registration' in n.lower() and n.endswith('.xlsx')]
            if len(names) != 2 or len({Path(n).name for n in names}) != 2:
                raise ValueError('Expected one course and one lab form per term')
            for name in names:
                (folder/Path(name).name).write_bytes(archive.read(name))
            config = TERMS[term]
            forms = tuple(replace(f, file='*Labs*' if f.is_lab else '*courses*') for f in config.forms)
            source = build_requests(replace(config, forms=forms), str(folder), lambda sid: 'raw-'+sid, [])
            source['mapped_student'] = source.student.map(mapping).fillna('')
            pairs = source.groupby(['mapped_student','course']).size().to_dict()
            reference = target[target.term_code.eq(term)]
            counts = [pairs.get(pair, 0) for pair in zip(reference.student, reference.course)]
            unresolved = reference.loc[[count != 1 for count in counts], 'request_id'].tolist()
            report[term] = {'training_requests':len(reference), 'uniquely_matched':len(reference)-len(unresolved),
                            'unresolved_request_ids':unresolved}
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--reconcile', action='store_true', help='Include exact reconstructed timetable and unique profile reconciliation')
    args = p.parse_args()
    if args.reconcile:
        from training_sources import load_training_sources
        _, report = load_training_sources(args.root)
    else:
        report = audit(args.root)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()


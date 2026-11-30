"""Run the reproducible Fall comparison from branch inputs into a new local folder.

This reproduces the existing retrospective feature preparation; it does not
yet retrain on features recalculated by the preliminary joint-optimizer check.
It proposes decisions only and never registers students or opens sections.
"""
import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT/'last-and-final-system'


def invoke(name, *args):
    subprocess.run([sys.executable, str(PROJECT/name), *map(str, args)], cwd=ROOT, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True, help='A new local output directory')
    p.add_argument('--prepare-only', action='store_true',
                   help='Prepare shared source evidence without fitting or allocating either tree')
    args = p.parse_args()
    run = args.output.resolve()
    run.mkdir(parents=True, exist_ok=False)
    sources, data, features, models = run/'sources', run/'last_final', run/'features', run/'models'
    sources.mkdir()
    if not args.prepare_only:
        invoke('train_from_organized.py', '--output', models)
    invoke('prepare_fall_source_tables.py', '--output', sources/'clean')
    invoke('prepare_fall_timetables.py', '--output', data)
    resis = sources/'resis'
    resis.mkdir()
    with zipfile.ZipFile(ROOT/'last_final_data/other data/resis source tables.zip') as z:
        for name in ('sections.csv','meetings.csv','sharing_groups.csv','rooms.csv','course_sections_by_semester.csv'):
            (resis/name).write_bytes(z.read(name))
    invoke('prepare_fall_tree_inputs.py', '--source', sources/'clean', '--timetable', data, '--output', features)
    shutil.copyfile(features/'fall_strict_option_clashes.csv', data/'fall_strict_option_clashes.csv')
    invoke('build_current_fall_clashes.py', '--run', run)
    if not args.prepare_only:
        invoke('run_prepared_fall.py', '--run', run, '--models', models)
    print(f'Local prepared evidence: {run}' if args.prepare_only else f'Local retrospective results: {data}')


if __name__ == '__main__':
    main()


"""Prepare the shared Fall input evidence from branch sources into a new folder.

This only prepares inputs: Fall source tables, timetables, RESIS evidence, tree
input features and clash evidence. It trains no model and allocates nothing. The
selected model is trained and run separately by train_selected_system.py and
run_selected_model.py. The 34/11-input research comparison is a separate study.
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
    args = p.parse_args()
    run = args.output.resolve()
    run.mkdir(parents=True, exist_ok=False)
    sources, data, features = run/'sources', run/'last_final', run/'features'
    sources.mkdir()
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
    print(f'Local prepared input evidence: {run}')


if __name__ == '__main__':
    main()

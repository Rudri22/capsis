"""Run the four-configuration retrospective comparison from organized branch data."""

import _paths  # Resolve the independent system without moving its files.
import argparse
from pathlib import Path
from run_fall_replay_from_branch import invoke


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True,help='A new local output directory')
    a=p.parse_args()
    output=a.output.resolve();output.mkdir(parents=True,exist_ok=False)
    original,updated=output/'original',output/'updated'
    invoke('run_fall_replay_from_branch.py','--output',original)
    invoke('prepare_updated_inputs.py','--run',original,'--output',updated)
    invoke('train_from_organized.py','--output',updated/'models','--updated-inputs',updated)
    invoke('run_prepared_fall.py','--run',original,'--models',updated/'models',
           '--updated-inputs',updated,'--results-output',updated/'results')
    invoke(Path(__file__).resolve().with_name('compare_input_versions.py'),'--run',original,'--updated-inputs',updated,'--output',output/'report')
    print(f'Local private comparison: {output/"report/CAP-SIS-comparison.html"}')


if __name__=='__main__':main()

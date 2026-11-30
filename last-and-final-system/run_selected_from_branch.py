"""Prepare, train and run the selected 18-input system from branch inputs.

One command: prepare shared Fall evidence, build updated inputs, build the
seven competition inputs, train the 18-input model, then run checks -> tree ->
allocator on the 188 Fall requests. Proposes decisions only; never registers a
student or opens a section.
"""
import argparse
from pathlib import Path

from run_fall_replay_from_branch import invoke


def run(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    prepared, updated = output / 'prepared', output / 'updated'
    competition, models = output / 'competition', output / 'models'
    invoke('run_fall_replay_from_branch.py', '--output', prepared, '--prepare-only')
    invoke('prepare_updated_inputs.py', '--run', prepared, '--output', updated)
    invoke('prepare_competition_inputs.py', '--updated-inputs', updated, '--run', prepared, '--output', competition)
    invoke('train_selected_system.py', '--updated-inputs', updated, '--competition', competition, '--output', models)
    invoke('run_selected_model.py', '--run', prepared, '--updated-inputs', updated,
           '--competition', competition, '--models', models, '--output', output / 'results')
    print(f'Selected 18-input system results: {output / "results"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='A new local output directory')
    args = parser.parse_args()
    run(args.output)


if __name__ == '__main__':
    main()

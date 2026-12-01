"""Prepare, train and run the selected 10-input system from branch inputs.

One command: prepare shared Fall evidence, build updated inputs, build the
seven competition inputs, train the 10-input model, then run checks -> tree ->
allocator on the 188 Fall requests. Proposes decisions only; never registers a
student or opens a section.
"""
import argparse
from pathlib import Path

from prepare_inputs import invoke


def run(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    input_prep, updated = output / 'input_prep', output / 'updated'
    competition, models = output / 'competition', output / 'models'
    invoke('prepare_inputs.py', '--output', input_prep)
    invoke('prepare_updated_inputs.py', '--run', input_prep, '--output', updated)
    invoke('prepare_competition_inputs.py', '--updated-inputs', updated, '--run', input_prep, '--output', competition)
    invoke('train_selected_system.py', '--updated-inputs', updated, '--competition', competition, '--output', models)
    invoke('run_selected_model.py', '--run', input_prep, '--updated-inputs', updated,
           '--competition', competition, '--models', models, '--output', output / 'results')
    print(f'Selected 10-input system results: {output / "results"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='A new local output directory')
    args = parser.parse_args()
    run(args.output)


if __name__ == '__main__':
    main()

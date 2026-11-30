"""Run the selected 18-input model (checks -> tree -> allocator) on Fall."""
import argparse
import json
from pathlib import Path

import joblib

from model_selection import DEFAULT_MODELS, validate_selected
from run_fall_replay_from_branch import invoke


def run(*, prepared_run, updated_inputs, competition, models, output):
    models = Path(models).resolve()
    metadata = json.loads((models / 'training_metadata.json').read_text(encoding='utf-8'))
    artifact = models / 'tree_selected_inputs_final.joblib'
    validate_selected(joblib.load(artifact), metadata, model_path=artifact)
    invoke('run_prepared_fall.py', '--run', prepared_run, '--models', models,
           '--updated-inputs', updated_inputs, '--competition', competition,
           '--results-output', output, '--schema', 'selected')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True, help='Verified prepared Fall source run')
    parser.add_argument('--updated-inputs', type=Path, required=True)
    parser.add_argument('--competition', type=Path, required=True)
    parser.add_argument('--models', type=Path, default=DEFAULT_MODELS)
    parser.add_argument('--output', type=Path, required=True, help='A new local result directory')
    args = parser.parse_args()
    run(prepared_run=args.run, updated_inputs=args.updated_inputs, competition=args.competition,
        models=args.models, output=args.output)


if __name__ == '__main__':
    main()

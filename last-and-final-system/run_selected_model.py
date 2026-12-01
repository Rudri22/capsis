"""Run the selected 10-input model (checks -> tree -> allocator) on a term.

After the replay, writes a plain-English explanation of every decision
(decision_explanations.xlsx) so staff can read why the model decided each
request. This runs for whatever term the pipeline processed.
"""
import argparse
import json
from pathlib import Path

import joblib

import explain_decisions
from model_selection import DEFAULT_MODELS, validate_selected
from run_fall_replay_from_branch import invoke


def run(*, prepared_run, updated_inputs, competition, models, output, term_label=''):
    models = Path(models).resolve()
    output = Path(output).resolve()
    metadata = json.loads((models / 'training_metadata.json').read_text(encoding='utf-8'))
    artifact = models / 'tree_selected_inputs_final.joblib'
    validate_selected(joblib.load(artifact), metadata, model_path=artifact)
    invoke('run_prepared_fall.py', '--run', prepared_run, '--models', models,
           '--updated-inputs', updated_inputs, '--competition', competition,
           '--results-output', output, '--schema', 'selected')
    # Write the plain-English explanations, once the replay produced its outputs.
    if (output / 'fall_selected_system_results.csv').exists() and (output / 'model_inputs_selected.csv').exists():
        frame = explain_decisions.build(output, models, model='selected')
        frame.to_csv(output / 'decision_explanations.csv', index=False)
        explain_decisions.to_excel(frame, output / 'decision explanations.xlsx', term_label)
        print(f"Wrote plain-English explanations for {len(frame)} requests")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True, help='Verified prepared Fall source run')
    parser.add_argument('--updated-inputs', type=Path, required=True)
    parser.add_argument('--competition', type=Path, required=True)
    parser.add_argument('--models', type=Path, default=DEFAULT_MODELS)
    parser.add_argument('--output', type=Path, required=True, help='A new local result directory')
    parser.add_argument('--term-label', default='', help='Optional label for the explanation file, e.g. "Fall 2027-2028"')
    args = parser.parse_args()
    run(prepared_run=args.run, updated_inputs=args.updated_inputs, competition=args.competition,
        models=args.models, output=args.output, term_label=args.term_label)


if __name__ == '__main__':
    main()

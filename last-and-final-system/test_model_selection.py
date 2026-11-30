import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import model_selection
import run_selected_model
import run_selected_from_branch


def fitted():
    recipe = dict(model_selection.selection()['recipe'])
    threshold = recipe.pop('new_section_threshold')
    return dict(inputs=model_selection.selection()['inputs'],
                tree=SimpleNamespace(get_params=lambda: recipe), new_section_threshold=threshold)


def metadata():
    return dict(feature_version='updated', training_requests=930, training_students=470,
                course_groups_sha256=model_selection.selection().get('course_groups_sha256'))


def test_selected_contract_is_the_18_input_model():
    profile = model_selection.selection()
    assert profile['schema'] == '11'
    assert profile['inputs'] == model_selection.SELECTED_BASE + model_selection.SELECTED_COMPETITION
    assert len(profile['inputs']) == 11
    assert set(profile['inputs']) <= set(model_selection.BASE_INPUTS + model_selection.COMPETITION_INPUTS)


def test_original_or_tuned_model_cannot_silently_replace_selected_baseline():
    model_selection.validate_selected(fitted(), metadata())
    with pytest.raises(ValueError, match='updated preparation'):
        model_selection.validate_selected(fitted(), dict(metadata(), feature_version='original'))
    candidate = fitted()
    candidate['tree'].get_params()['min_samples_leaf'] = 10
    with pytest.raises(ValueError, match='min_samples_leaf'):
        model_selection.validate_selected(candidate, metadata())
    smaller = fitted()
    smaller['inputs'] = model_selection.SELECTED_BASE
    with pytest.raises(ValueError, match='approved 11 inputs'):
        model_selection.validate_selected(smaller, metadata())
    old_preparation = metadata(); old_preparation.pop('course_groups_sha256')
    with pytest.raises(ValueError, match='shared-course preparation'):
        model_selection.validate_selected(fitted(), old_preparation)


def test_selected_inputs_preserve_unknowns_without_requiring_extra_fields():
    columns = model_selection.selection()['inputs']
    features = pd.DataFrame({c: [1, np.nan] for c in columns}, index=['a', 'b'])
    features['major'] = ['ECE', None]
    before = features.copy(deep=True)
    report = model_selection.input_quality(features)
    assert report['inputs'] == 11
    assert all(n == 1 for n in report['missing_by_input'].values())
    pd.testing.assert_frame_equal(features, before)
    with pytest.raises(ValueError, match='exactly the 11'):
        model_selection.input_quality(features.assign(decision='requested section'))


def test_selected_runner_runs_the_selected_schema_with_competition(tmp_path, monkeypatch):
    import joblib
    models = tmp_path / 'models'
    models.mkdir()
    (models / 'training_metadata.json').write_text(json.dumps(metadata()))
    (models / 'tree_selected_inputs_final.joblib').write_bytes(b'stub')
    monkeypatch.setattr(joblib, 'load', lambda path: fitted())
    checks, calls = [], []
    monkeypatch.setattr(run_selected_model, 'validate_selected', lambda *a, **k: checks.append((a, k)))
    monkeypatch.setattr(run_selected_model, 'invoke', lambda *args: calls.append(args))
    run_selected_model.run(prepared_run=tmp_path / 'prepared', updated_inputs=tmp_path / 'updated',
                           competition=tmp_path / 'competition', models=models, output=tmp_path / 'output')
    assert len(checks) == 1
    assert calls[0][0] == 'run_prepared_fall.py'
    assert calls[0][-2:] == ('--schema', 'selected')
    assert '--competition' in calls[0] and '--updated-inputs' in calls[0]


def test_selected_workflow_builds_competition_and_trains_the_selected_model(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(run_selected_from_branch, 'invoke', lambda name, *args: calls.append((name, args)))
    run_selected_from_branch.run(tmp_path / 'new-run')
    names = [c[0] for c in calls]
    assert names == ['run_fall_replay_from_branch.py', 'prepare_updated_inputs.py',
                     'prepare_competition_inputs.py', 'train_selected_system.py', 'run_selected_model.py']
    assert '--prepare-only' in calls[0][1]
    with pytest.raises(FileExistsError):
        run_selected_from_branch.run(tmp_path / 'new-run')

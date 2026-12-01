"""Build the seven competition inputs; the selected model uses three of them.

Consumes the system's own prepared artifacts: the verified updated-input
directory (prepare_updated_inputs.py) and the prepared Fall run
(run_fall_replay_from_branch.py). Produces labeled competition features for
the 930 training and 188 Fall requests, the RESIS-vs-override check behind the
estimated-openings input, and per-request evidence. Reference department
decisions are never read into the feature tables.
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

PROJECT = Path(__file__).resolve().parent
ROOT = PROJECT.parent
import sys
sys.path[:0] = [str(PROJECT), str(ROOT / 'pipeline')]

from competition_inputs import build, openings_table, timetables, FEATURES, EXTRA_INPUTS
from course_identity import course_key
from validate_updated_inputs import load_updated
import request_notes

BASE_LABELS = {
    'major': 'Student major', 'class_level': 'Student academic class level',
    'submit_rank': 'Relative submission position in the term', 'course_level': 'Course level',
    'sections_of_course': 'Number of physical sections in the course',
    'n_clash_free_options': 'Options observed to be clash-free after preliminary checks',
    'course_total_requests_per_seat': 'Course requests per combined published seat',
    'asked_fill_rank': 'Requested section earlier-demand rank',
    'asked_room_seats_left_at_open': 'Shared room space at opening for the requested section',
    'asked_section_registered_requesters': 'Other requesters registered in the requested section (scaled)',
    'course_unmet_room': 'Course requests minus shared room space at opening',
}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def prepare(updated, run, output):
    updated, run, output = (Path(p).resolve() for p in (updated, run, output))
    if output.exists():
        raise ValueError('Choose a new competition-input output directory')
    original = pd.read_csv(ROOT / 'last_final_data/34 input clean data.csv',
                           dtype={'request_id': str, 'student': str}).set_index('request_id')
    train = load_updated(updated, 'training', original, ROOT)
    fall = load_updated(updated, 'fall', pd.read_pickle(run / 'features/fall_tree_inputs.pkl'), ROOT, run=run)
    if len(train) != 930 or train.student.nunique() != 470 or len(fall) != 188 or fall.student.nunique() != 145:
        raise ValueError('Approved cohorts changed')
    output.mkdir(parents=True, exist_ok=False)

    train_requests = read(updated / 'training_sources/requests.csv')
    fall_requests = read(run / 'sources/clean/requests.csv')
    overrides = pd.concat([read(updated / 'training_sources/overrides.csv'),
                           read(run / 'sources/clean/overrides.csv')])
    terms = {str(t) for t in pd.concat([train_requests, fall_requests]).term_code}
    openings = openings_table(ROOT, terms, overrides)
    wanted = {(str(t), course_key(str(t), c)) for t, c in
              pd.concat([train_requests, fall_requests])[['term_code', 'course']].itertuples(index=False)}
    openings = openings[[k in wanted for k in zip(openings.term_code, openings.course)]].reset_index(drop=True)
    openings.to_csv(output / 'estimated-openings-resis-vs-overrides.csv', index=False)

    workbooks = request_notes.extract(output / '_department-workbooks')
    frame = pd.read_pickle(run / 'features/fall_option_frame.pkl')
    fall_candidates = frame[frame.request_id.isin(fall.index) & ~frame.is_new_section_option.astype(bool)][
        ['request_id', 'term_code', 'option_id']].drop_duplicates()
    meet = lambda p: pd.read_csv(p, dtype={'crn': str, 'term_code': str})
    cohorts = {
        'training': (train, train_requests, read(updated / 'training_sources/sections.csv')[['term_code', 'course', 'crn']],
                     read(updated / 'training_candidates.csv'), json.loads((updated / 'training_checks.json').read_text()),
                     meet(updated / 'training_sources/meetings.csv'), timetables(ROOT / 'last_final_data/training data time tables.csv')),
        'fall': (fall, fall_requests, read(run / 'sources/clean/sections.csv')[['term_code', 'course', 'crn']],
                 fall_candidates, json.loads((updated / 'fall_checks.json').read_text()),
                 meet(run / 'sources/clean/meetings.csv'), timetables(ROOT / 'last_final_data/testing data timetables.csv')),
    }
    tables = {}
    for name, (table, req, inv, cand, chk, meetings, tt) in cohorts.items():
        notes, unlinked = request_notes.link(req, workbooks)
        unlinked.to_csv(output / f'{name}-unlinked-workbook-rows.csv', index=False)
        feats, audit = build(table, req, inv, cand, chk, meetings, tt, openings, notes)
        feats.to_csv(output / f'{name}-competition-features.csv', index_label='request_id')
        audit.join(notes).to_csv(output / f'{name}-feature-evidence.csv', index_label='request_id')
        tables[name] = feats

    catalog = []
    for column in list(selection_base()) + EXTRA_INPUTS:
        if column in FEATURES:
            item = dict(input=column, role='COMPETITION INPUT', **FEATURES[column])
        else:
            item = dict(input=column, role='SELECTED BASE INPUT', label=BASE_LABELS[column],
                        source='Unchanged verified selected 10-input preparation.', unknown='Original missing values remain unknown.')
        for name in tables:
            item[name + '_missing'] = int(tables[name][column].isna().sum()) if column in tables[name] else 0
        catalog.append(item)
    (output / 'feature-catalog.json').write_text(json.dumps(catalog, indent=2), encoding='utf-8')

    manifest = dict(
        updated_manifest_sha256=digest(updated / 'manifest.json'),
        fall_feature_manifest_sha256=digest(run / 'features/manifest.json'),
        resis_archive_sha256=digest(ROOT / 'last_final_data/other data/resis source tables.zip'),
        department_data_sha256=digest(ROOT / 'last_final_data/real department data.zip'),
        competition_inputs=EXTRA_INPUTS,
        outputs={name: digest(output / f'{name}-competition-features.csv') for name in tables})
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps({'training_features': tables['training'].shape, 'fall_features': tables['fall'].shape,
                      'competition_inputs': EXTRA_INPUTS}, indent=2))
    return output


def selection_base():
    from model_selection import BASE_INPUTS
    return BASE_INPUTS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--updated-inputs', type=Path, required=True)
    p.add_argument('--run', type=Path, required=True, help='Prepared Fall source run')
    p.add_argument('--output', type=Path, required=True, help='New competition-input directory')
    a = p.parse_args()
    prepare(a.updated_inputs, a.run, a.output)


if __name__ == '__main__':
    main()

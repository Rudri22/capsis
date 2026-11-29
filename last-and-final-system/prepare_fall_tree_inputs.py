"""Rebuild the previously evaluated Fall tree inputs from prepared local data.

This is a retrospective feature rebuild, not yet the approved preliminary
joint-optimizer pass and not an allocator run. Outputs are local intermediates.
"""
import argparse
import hashlib
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_SHA256 = '2416734808f1a8538608ea0e85c320ecf1aa18514dde7c90062b8474df05c007'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate(root, source, timetable):
    sm = json.loads((source/'manifest.json').read_text(encoding='utf-8'))
    tm = json.loads((timetable/'manifest.json').read_text(encoding='utf-8'))
    for name, expected in sm['inputs'].items():
        if digest(root/name) != expected:
            raise ValueError('Source inputs changed; rebuild source tables')
    for folder, manifest in ((source, sm), (timetable, tm)):
        for name, expected in manifest['outputs'].items():
            if digest(folder/name) != expected:
                raise ValueError('An intermediate table changed; rebuild it')
    if (digest(root/'last_final_data/testing data timetables.csv') != tm['reference_sha256'] or
        digest(root/'last-and-final-system/fall_no_fixed_meetings.csv') != tm['no_fixed_sha256']):
        raise ValueError('Timetable inputs changed; rebuild timetables')


def prepare(root, source, timetable, output):
    root, source, timetable, output = (Path(p).resolve() for p in (root, source, timetable, output))
    if output.exists():
        raise ValueError('Choose a new output directory')
    validate(root, source, timetable)
    project = root/'last-and-final-system'
    sys.path.insert(0, str(root/'model'))
    sys.path.insert(0, str(project/'replay_model'))
    sys.path.insert(0, str(project/'pr53'/'web'))
    from capsis_model import trees
    data = root/'last_final_data'
    archive = data/'other data'/'resis source tables.zip'
    if digest(archive) != ARCHIVE_SHA256:
        raise ValueError('Archived section and room tables differ from the verified source')
    reference = pd.read_csv(data/'testing data timetables.csv', dtype=str, keep_default_na=False)
    en = pd.read_csv(timetable/'fall_no_grants_enrollments.csv', dtype=str, keep_default_na=False)
    meetings = pd.read_csv(timetable/'fall_no_grants_meetings.csv', dtype=str, keep_default_na=False)
    meetings['meeting_mode'] = ''
    meetings['meeting_mode_verified'] = ''
    special = en[en.meeting_status.ne('timed')].copy()
    special['days'] = special['start_minute'] = special['end_minute'] = ''
    special['meeting_mode'] = special.meeting_status.map(
        lambda x: 'asynchronous' if x == 'user_confirmed_no_fixed_meeting' else '')
    special['meeting_mode_verified'] = special.meeting_status.map(
        lambda x: 'true' if x == 'user_confirmed_no_fixed_meeting' else '')
    meetings = pd.concat([meetings, special[meetings.columns]], ignore_index=True)
    provenance = 'organized_fall_grants_removed'
    en['schedule_provenance'] = provenance
    meetings['schedule_provenance'] = provenance
    with tempfile.TemporaryDirectory(prefix='capsis-fall-feature-') as temp:
        temp = Path(temp)
        resis = temp/'resis'; resis.mkdir()
        schedules = temp/'schedules'; schedules.mkdir()
        with zipfile.ZipFile(archive) as z:
            needed = {'sections.csv','meetings.csv','sharing_groups.csv','rooms.csv','course_sections_by_semester.csv'}
            if not needed.issubset(set(z.namelist())):
                raise ValueError('Archived source tables are incomplete')
            for name in needed:
                (resis/name).write_bytes(z.read(name))
        en.to_csv(schedules/'schedules_without_granted_sections.csv', index=False)
        meetings.to_csv(schedules/'meetings_without_granted_sections.csv', index=False)
        frame, decisions = trees.load_frame(str(source), str(resis), str(schedules),
                                            department=True, terms=[202710])
        table = trees.request_table(frame, decisions, terms=[202710])
    ids = list(reference['Request ID'])
    if len(ids) != 188 or len(set(ids)) != 188 or not set(ids).issubset(table.index):
        raise ValueError('Unable to build a feature row for every retained request')
    table = table.reindex(ids)
    frame = frame[frame.request_id.isin(ids)].copy()
    columns = json.loads((root/'model/released/selected_tree.json').read_text(encoding='utf-8'))['input_columns']
    if len(columns) != 34 or not set(columns).issubset(table.columns):
        raise ValueError('Tree input schema is incomplete')
    output.mkdir(parents=True, exist_ok=False)
    table.to_pickle(output/'fall_tree_inputs.pkl')
    frame.to_pickle(output/'fall_option_frame.pkl')
    clashes = frame.loc[~frame.is_new_section_option.astype(bool),
                        ['request_id','option_id','clash_minutes']].drop_duplicates()
    if clashes.duplicated(['request_id','option_id']).any():
        raise ValueError('Conflicting option clash values')
    clashes.to_csv(output/'fall_strict_option_clashes.csv', index=False)
    manifest = {'source_manifest_sha256':digest(source/'manifest.json'),
                'timetable_manifest_sha256':digest(timetable/'manifest.json'),
                'section_archive_sha256':digest(archive),
                'outputs':{n:digest(output/n) for n in ('fall_tree_inputs.pkl','fall_option_frame.pkl',
                                                        'fall_strict_option_clashes.csv')}}
    (output/'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(f'Prepared {len(table)} Fall feature rows and {len(clashes)} candidate-section clash values.')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--timetable', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    prepare(a.root, a.source, a.timetable, a.output)


if __name__ == '__main__':
    main()


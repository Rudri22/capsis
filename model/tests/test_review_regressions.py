"""Independent review regressions (Rudy, PR #49 review, 15 Nov 2026); synthetic data only.

Kept as the reviewer wrote them: they failed on commit 8dc9afb and are the acceptance cases for
the fixes (decisions 69-73)."""
import sys
from unittest.mock import Mock

import pandas as pd

from capsis_model import cleaning, department, trees
from capsis_model.data import DEV_TERMS


def test_future_forms_do_not_change_request_time_student_inputs():
    rows = pd.DataFrame([
        dict(request_id='early', term_code=202520, academic_year='2024-2025', student='synthetic',
             staff_added=True, major=None, class_code=None, class_level=float('nan'),
             course='EECE 210'),
        dict(request_id='future', term_code=202610, academic_year='2025-2026', student='synthetic',
             staff_added=False, major='CSE', class_code='E4', class_level=4, course='EECE 210'),
    ])
    before = cleaning.fill_staff_typed(rows.iloc[:1], None)
    after = cleaning.fill_staff_typed(rows, None)
    assert pd.isna(after.loc[0, 'major']), \
        f"Future form injected {after.loc[0, 'major']} (before it was {before.loc[0, 'major']})"


def test_shared_room_reserve_is_counted_once():
    rows = pd.DataFrame([
        dict(request_id='r', term_code=DEV_TERMS[0], student='synthetic', outcome='placed_requested',
             option_id=c, is_new_section_option=False, is_requested_section=(c == '10'),
             room_seats_left_at_open=10, course_seats_published=80,
             course_total_requests_per_seat=15 / 80)
        for c in ['10', '11']
    ])
    decisions = pd.DataFrame([dict(request_id='r', section_from=None, label_source=None)])
    value = trees.request_table(rows, decisions).loc['r', 'course_unmet_room']
    assert value == 5, f'15 requests minus one shared pool of 10 should be 5, got {value}'


def test_unlabelled_earliest_request_still_sets_form_opening_cutoff():
    frame = pd.DataFrame([dict(request_id='labelled', term_code=202610)])
    requests = pd.DataFrame([
        dict(request_id='unlabelled', term_code=202610, start_time='2025-05-01 09:00',
             completion_time='2025-05-01 09:05'),
        dict(request_id='labelled', term_code=202610, start_time='2025-05-05 09:00',
             completion_time='2025-05-05 09:05'),
    ])
    assert department.form_opened(frame, requests).loc[202610] == pd.Timestamp('2025-05-01 09:05')


def test_used_then_dropped_capacity_grants_do_not_create_phantom_free_seats():
    term = 202610
    frame = pd.DataFrame([dict(request_id='r', term_code=term, student='requester', option_id='10',
                               capacity=40)])
    requests = pd.DataFrame([dict(request_id='r', term_code=term, start_time='2025-05-01 09:00',
                                  completion_time='2025-05-01 09:05')])
    dept = {
        'enrollments': pd.DataFrame([dict(term_code=term, student=s, crn=99)
                                     for s in ['requester', 'later-dropped']]),
        'overrides': pd.DataFrame([dict(term_code=term, student='later-dropped', crn=10,
                                        override_code='EA_CAP', activity_date='2025-05-02 09:00',
                                        used=True)]),
        'resis_sections': pd.DataFrame([dict(term_code=term, crn=10, enrolled=40, public_limit=40)]),
        'resis_meetings': pd.DataFrame(columns=['term_code', 'crn', 'room_capacity',
                                                'group_enrolled', 'group_crns']),
    }
    decisions = pd.DataFrame(columns=['term_code', 'student', 'outcome', 'placed_crn'])
    result = department._seats(frame, dept, decisions, requests)
    assert result.loc[0, 'free_seats_at_open'] == 0, result.to_dict()


def test_final_evaluation_honors_explicit_training_settings(monkeypatch, tmp_path):
    from capsis_model.__main__ import main
    table = pd.DataFrame({'term_code': [DEV_TERMS[0]], 'decision': ['requested section'],
                          'label_flagged': [True]})
    monkeypatch.setattr(trees, 'load_frame', lambda *a, **kw: (None, None))
    monkeypatch.setattr(trees, 'request_table', lambda *a, **kw: table)
    result = {'models': {'tree': {'accuracy': 0, 'balanced_accuracy': 0, 'kappa': 0, 'requests': 1},
                         'majority': {'accuracy': 0}}}
    final = Mock(return_value=result)
    monkeypatch.setattr(trees, 'final_test', final)
    monkeypatch.setattr(sys, 'argv', ['capsis_model', 'trees', '--clean', 'unused', '--out',
                                      str(tmp_path), '--final', '--weighting', 'balanced',
                                      '--train-without-flagged', '--group-by', 'course', '--quick'])
    main()
    assert final.call_args.kwargs.get('weighting') == 'balanced', final.call_args.kwargs

import pandas as pd

import competition_inputs as f
import request_notes as rn
from model_selection import BASE_INPUTS, COMPETITION_INPUTS, SELECTED_INPUTS, SELECTED_BASE, SELECTED_COMPETITION


def facts(level, minute):
    return dict(level=level, time=pd.Timestamp('2026-04-29 08:00') + pd.Timedelta(minutes=minute))


def test_selected_contract_is_chosen_subset():
    assert SELECTED_INPUTS == SELECTED_BASE + SELECTED_COMPETITION
    assert len(SELECTED_INPUTS) == 11
    assert set(SELECTED_INPUTS) <= set(BASE_INPUTS + COMPETITION_INPUTS)
    assert f.EXTRA_INPUTS == COMPETITION_INPUTS


def test_priority_is_e4_then_submission_time_and_ignores_clash():
    assert f.order(facts('E4', 9), facts('E3', 1)) is True
    assert f.order(facts('E3', 1), facts('E4', 9)) is False
    assert f.order(facts('E3', 1), facts('E3', 5)) is True
    assert f.order(facts('E3', 5), facts('E3', 5)) is None
    assert f.order(facts(None, 1), facts('E3', 5)) is None


def test_timetable_overlap_detection():
    entries = f.ENTRY.findall('EECE 430 (CRN 11413) [TR 08:00-09:15] | MATH 202 (CRN 12194) [MWF 11:00-11:50]')
    slots = {course: f.slots(spec) for course, _, spec in entries}
    assert f.overlaps([('T', 500, 560)], slots['EECE 430'])
    assert not f.overlaps([('M', 600, 650)], slots['EECE 430'])


def test_joker_wording_recognizer():
    for yes in ['all sec', 'Any section at 2', 'any section is fine', 'I can take any section']:
        assert rn.JOKER.search(yes), yes
    for no in ['now all sections are full', 'cant take any section', 'with all other sections',
               'since all sections of STAT 230 are', 'restriction removed for all levels']:
        assert not rn.JOKER.search(no), no


def test_alternatives_ignore_requested_course_but_count_other_course_clash():
    table = pd.DataFrame({'term_code': ['202710'], 'course': ['EECE 455'], 'student': ['S1']}, index=['r1'])
    requests = pd.DataFrame([dict(request_id='r1', term_code='202710', course='EECE 455', requested_crn='11436',
        requested_crn_raw='11436', student='S1', class_code='E3', staff_added='False',
        completion_time='2026-04-29 08:00:00', source_identity_status='')])
    inventory = pd.DataFrame({'term_code': ['202710'] * 3, 'course': ['EECE 455'] * 3, 'crn': ['11436', '11437', '11438']})
    candidates = pd.DataFrame({'request_id': ['r1'] * 3, 'option_id': ['11436', '11437', '11438']})
    checks = [dict(request_id='r1', option_id=c, rules=[dict(rule='R1', status='PASS')]) for c in ['11436', '11437', '11438']]
    meetings = pd.DataFrame({'term_code': ['202710'] * 3, 'crn': ['11436', '11437', '11438'], 'days': ['TR', 'MW', 'TR'],
                             'start_minute': [480, 600, 840], 'end_minute': [555, 675, 915]})
    timetable = {'r1': ('202710', [('EECE 455', '11999', [('M', 600, 675)]), ('EECE 430', '11413', [('T', 850, 900)])])}
    openings = pd.DataFrame({'term_code': ['202710'], 'course': ['EECE 455'], 'estimated_openings': [24.0]})
    notes = pd.DataFrame(index=pd.Index([], name='request_id'))
    out, audit = f.build(table, requests, inventory, candidates, checks, meetings, timetable, openings, notes)
    assert out.at['r1', 'clash_free_alternatives'] == 1
    assert audit.at['r1', 'alternatives_clashing_other_courses'] == 1
    assert out.at['r1', 'estimated_openings'] == 24
    assert out.at['r1', 'joker'] == 0

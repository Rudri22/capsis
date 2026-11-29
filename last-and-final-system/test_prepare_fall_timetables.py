import pandas as pd
import pytest

from prepare_fall_timetables import prepare


def rows(text):
    return pd.DataFrame([{'Term code': '202710', 'Request ID': '202710-0001',
                          'Student pseudonym': 'S-test',
                          'Timetable without identified granted sections': text}])


def policy():
    return pd.DataFrame([{'term_code':'202710', 'course':'PHIL 200A', 'crn':'12828',
                          'meeting_mode':'online_no_fixed_meeting', 'evidence':'user_confirmed'}])


def test_preserves_multiple_meetings_and_unknown_times():
    en, meetings = prepare(rows('EECE 200 (CRN 11111) [MW 12:30-13:45; W 15:30-18:15] | '
                                'PHIL 200A (CRN 12828) [no fixed meeting time (user confirmed)] | '
                                'EXCH 079 (CRN 13616) [meeting time unavailable]'), policy())
    assert list(en.meeting_status) == ['timed', 'user_confirmed_no_fixed_meeting', 'meeting time unavailable']
    assert list(zip(meetings.days, meetings.start_minute, meetings.end_minute)) == [('MW', 750, 825), ('W', 930, 1095)]


def test_rejects_unconfirmed_no_fixed_meeting():
    with pytest.raises(ValueError, match='confirmed evidence'):
        prepare(rows('EECE 200 (CRN 11111) [no fixed meeting time (user confirmed)]'), policy())


def test_rejects_conflicting_timetables_for_same_student():
    one = rows('EECE 200 (CRN 11111) [MW 12:30-13:45]')
    two = rows('EECE 201 (CRN 11112) [T 12:30-13:45]')
    two.loc[0, 'Request ID'] = '202710-0002'
    with pytest.raises(ValueError, match='conflicting timetables'):
        prepare(pd.concat([one, two]), policy())


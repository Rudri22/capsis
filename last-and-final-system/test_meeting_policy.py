from types import SimpleNamespace
from meeting_policy import has_confirmed_no_fixed_meeting

def test_confirmation_is_term_course_section_specific_and_does_not_erase_timed_meetings():
    known={('202710','PHIL 200A','12828')}
    row=SimpleNamespace(term_code='202710',course='PHIL 200A',crn='12828',
                        meeting_status='incomplete_or_unscheduled',timed_meetings='0',untimed_components='0')
    assert has_confirmed_no_fixed_meeting(row,known)
    row.term_code='202620'
    assert not has_confirmed_no_fixed_meeting(row,known)
    row.term_code='202710';row.timed_meetings='1'
    assert not has_confirmed_no_fixed_meeting(row,known)

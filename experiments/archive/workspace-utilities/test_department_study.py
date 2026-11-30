import pandas as pd
import pytest
from department_study import paired_loads, room_intervals, preferences, placement_counts


def test_paired_background_keeps_noncohort_enrollment():
    enrolled=pd.Series({'a':50.,'b':20.})
    department=pd.Series({'a':24,'b':5})
    system=pd.Series({'a':31,'b':3})
    result=paired_loads(enrolled,department,system)
    assert result.to_dict()=={'a':57.,'b':18.}
    assert result.sum()-enrolled.sum()==system.sum()-department.sum()
    assert paired_loads(enrolled,department,department).equals(enrolled)


def test_negative_background_is_not_silently_clipped():
    with pytest.raises(ValueError,match='exceed archived'):
        paired_loads(pd.Series({'a':2.}),pd.Series({'a':3}),pd.Series({'a':1}))


def test_switch_release_is_explicit_sensitivity():
    load=paired_loads(pd.Series({'a':5.}),pd.Series({'a':2}),pd.Series({'a':1}),pd.Series({'a':6}))
    assert load['a']==-2.  # caller flags the contradiction, rather than inventing zero


def test_one_student_section_seat_counts_once():
    frame=pd.DataFrame({'student':['x','x','y'],'crn':['a','a','a']})
    assert placement_counts(frame,'crn').to_dict()=={'a':2}


def meeting(crn,start,end,capacity=20):
    return dict(crn=crn,room='Room A',days='M',start_24=start,end_24=end,room_capacity=str(capacity))


def test_partial_room_overlap_sums_crns_once_even_with_duplicate_meetings():
    m=pd.DataFrame([meeting('a','09:00','10:00'),meeting('a','09:00','10:00'),meeting('b','09:30','10:30')])
    slots,issues=room_intervals(m,{'a'})
    assert [(r['start'],r['end'],r['crns']) for r in slots]==[(540,570,['a']),(570,600,['a','b'])]
    assert not issues


def test_conflicting_room_capacity_stays_unknown():
    m=pd.DataFrame([meeting('a','09:00','10:00',20),meeting('b','09:00','10:00',30)])
    slots,issues=room_intervals(m,{'a'})
    assert not slots and 'a' in issues


def test_missing_times_and_no_meetings_are_unknown():
    m=pd.DataFrame([meeting('a','','')])
    slots,issues=room_intervals(m,{'a','b'})
    assert not slots and 'a' in issues and 'b' in issues


def test_corrected_preference_overrides_original_and_blank_remains_unknown():
    req=pd.DataFrame({'course':['C']*3,'cross_listed_as':['']*3,
        'requested_crn_raw':['10000','all sections',''],
        'requested_crn':['10001','','']},index=['corrected','any','unknown'])
    sec=pd.DataFrame({'course':['C','C','D']},index=['10000','10001','20000'])
    p=preferences(req,sec,{'corrected'})
    assert p['corrected']['choices']==['10001']
    assert p['any']['choices']==['10000','10001']
    assert p['unknown']['choices']==[]

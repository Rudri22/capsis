import pandas as pd
import pytest
from replay_capacity import cohort_snapshot,room_inventory,verify_proposals


def snapshot_data():
    sections=pd.DataFrame([dict(crn='a',course='C',enrolled='10',estimated_start_enrollment_all_used_overrides='5'),
        dict(crn='b',course='D',enrolled='7',estimated_start_enrollment_all_used_overrides='1')]).set_index('crn',drop=False)
    req=pd.DataFrame([dict(request_id='r',term_code='T',student='s',course='C',cross_listed_as='')]).set_index('request_id')
    dec=pd.DataFrame([dict(request_id='r',outcome='placed_requested',placed_crn='a')]).set_index('request_id')
    return sections,req,dec


def test_outside_cohort_seats_stay_counted_and_department_replay_conserves_archive():
    sections,req,dec=snapshot_data()
    snap,meta=cohort_snapshot(sections,req,dec,['r'],'T')
    assert snap.loc['a','protected_background']==9
    assert snap.loc['b','protected_background']==7
    assert (snap.protected_background+snap.selected_recorded_seats).equals(snap.archived_enrollment)
    assert meta['distinct_selected_seats']==1


def test_cohort_double_reference_does_not_create_two_seats():
    sections,req,dec=snapshot_data()
    req=pd.concat([req,req.rename(index={'r':'r2'})]);dec=pd.concat([dec,dec.rename(index={'r':'r2'})])
    snap,_=cohort_snapshot(sections,req,dec,['r','r2'],'T')
    assert snap.loc['a','selected_recorded_seats']==1


def test_negative_estimates_and_negative_reconciliation_require_review():
    sections,req,dec=snapshot_data();sections.loc['a','enrolled']='0';sections.loc['b','estimated_start_enrollment_all_used_overrides']='-1'
    snap,_=cohort_snapshot(sections,req,dec,['r'],'T')
    assert snap.loc['a','protected_background']==-1
    assert 'exceed' in snap.loc['a','status']
    assert 'negative original' in snap.loc['b','status']


def test_wrong_term_or_course_cannot_be_subtracted():
    sections,req,dec=snapshot_data()
    with pytest.raises(ValueError,match='another term'):cohort_snapshot(sections,req,dec,['r'],'OTHER')
    req.loc['r','course']='OTHER'
    with pytest.raises(ValueError,match='course differs'):cohort_snapshot(sections,req,dec,['r'],'T')


def rooms():
    return pd.DataFrame([dict(term_code='T',crn='a',course='C',room='R',days='M',start_24='09:00',end_24='10:00',room_capacity='20'),
        dict(term_code='T',crn='b',course='D',room='R',days='M',start_24='09:30',end_24='10:30',room_capacity='20')])


def test_partial_shared_room_counts_noncohort_section_and_duplicate_meeting_once():
    sections,req,dec=snapshot_data();snap,_=cohort_snapshot(sections,req,dec,['r'],'T')
    m=rooms();m=pd.concat([m,m.iloc[[0]]])
    inventory,by_section,issues=room_inventory(m,snap,pd.DataFrame())
    overlap=inventory['room:R:M:570-600']
    assert overlap['protected_background']==16 and overlap['remaining']==4
    assert not issues
    assert len(by_section['a'])==2
    assert verify_proposals([{'crn':'a'}]*4,snap,inventory,by_section)['checked']
    with pytest.raises(ValueError,match='Room accounting invariant'):
        verify_proposals([{'crn':'a'}]*5,snap,inventory,by_section)


def test_existing_overcapacity_never_authorizes_an_additional_seat():
    sections,req,dec=snapshot_data();sections.loc['b','enrolled']='30'
    snap,_=cohort_snapshot(sections,req,dec,['r'],'T')
    inventory,by_section,_=room_inventory(rooms(),snap,pd.DataFrame())
    assert inventory['room:R:M:570-600']['remaining']==0
    with pytest.raises(ValueError,match='Room accounting invariant'):
        verify_proposals([{'crn':'a'}],snap,inventory,by_section)


def test_conflicting_capacity_never_supplies_a_guessed_room_size():
    sections,req,dec=snapshot_data();snap,_=cohort_snapshot(sections,req,dec,['r'],'T')
    m=rooms();m.loc[1,'room_capacity']='30'
    _,_,issues=room_inventory(m,snap,pd.DataFrame())
    assert 'conflicting physical' in issues['a']


def test_unknown_time_for_another_room_user_is_not_treated_as_empty():
    sections,req,dec=snapshot_data();snap,_=cohort_snapshot(sections,req,dec,['r'],'T')
    m=rooms();m.loc[1,'start_24']=''
    _,_,issues=room_inventory(m,snap,pd.DataFrame())
    assert 'unknown timing' in issues['a']

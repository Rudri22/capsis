import pandas as pd
import pytest

from evaluate_depth_comparison import balance, preferences, placement_counts, transitions


def test_preferences_keep_unknowns_and_wrong_course_crns_out_of_success_counts():
    sections = pd.DataFrame({'crn': ['a', '12345', '99999'], 'course': ['C', 'C', 'D']}).set_index('crn')
    requests = pd.DataFrame([
        dict(request_id='empty', course='C', cross_listed_as='', requested_crn_raw='', requested_crn=''),
        dict(request_id='wrong', course='C', cross_listed_as='', requested_crn_raw='99999', requested_crn='99999'),
        dict(request_id='any', course='C', cross_listed_as='', requested_crn_raw='all sections', requested_crn=''),
        dict(request_id='corrected', course='C', cross_listed_as='', requested_crn_raw='', requested_crn='12345'),
    ]).set_index('request_id')
    result = preferences(requests, sections, {'corrected'})
    assert result['empty'] == result['wrong'] == set()
    assert result['any'] == {'a', '12345'}
    assert result['corrected'] == {'12345'}


def test_balance_counts_external_room_users_and_worst_required_room():
    sections = pd.DataFrame({'crn': ['a', 'c'], 'course': ['C', 'C'],
                             'published_capacity_used': ['10', '10']}).set_index('crn')
    snapshot = pd.DataFrame({'crn': ['a', 'b', 'c'], 'protected_background': ['4', '6', '2'],
                            'status': ['usable_conditional_reconstruction'] * 3}).set_index('crn')
    rooms = {
        'shared': dict(members=['a', 'b'], physical_capacity=20),
        'other_meeting': dict(members=['a'], physical_capacity=10),
        'c_room': dict(members=['c'], physical_capacity=10),
    }
    proposals = pd.DataFrame({'student': ['s', 's'], 'proposed_crn': ['a', 'a']})
    assert placement_counts(proposals).to_dict() == {'a': 1}
    result = balance(proposals, sections, snapshot, rooms, {'C'})
    # Shared room: (4 + 1 + 6)/20 = .55, other a meeting .50; c is .20.
    assert result['physical_room_gap'] == pytest.approx(.35)
    assert result['published_section_gap'] == pytest.approx(.30)
    assert result['physical_balance_courses'] == 1


def test_uncertain_course_is_excluded_instead_of_being_reported_as_balanced():
    sections = pd.DataFrame({'crn': ['a', 'b'], 'course': ['C', 'C'],
                             'published_capacity_used': ['10', '10']}).set_index('crn')
    snapshot = pd.DataFrame({'crn': ['a', 'b'], 'protected_background': ['4', '2'],
                            'status': ['usable_conditional_reconstruction', 'negative original estimate requires review']}).set_index('crn')
    rooms = {'a': dict(members=['a'], physical_capacity=10), 'b': dict(members=['b'], physical_capacity=10)}
    result = balance(pd.DataFrame(columns=['student', 'proposed_crn']), sections, snapshot, rooms, {'C'})
    assert result['physical_room_gap'] is None
    assert result['physical_balance_courses'] == 0
    assert 'b' in result['per_course']['C']['physical_exclusion']


def test_equal_net_placements_still_reveal_individual_gains_and_losses():
    before = pd.DataFrame({'proposed_crn': ['a', ''], 'tree_prediction': ['requested section', 'new section']}, index=['r1', 'r2'])
    after = pd.DataFrame({'proposed_crn': ['', 'b'], 'tree_prediction': ['new section', 'another section']}, index=['r1', 'r2'])
    result = transitions(before, after, {'r1': {'a'}, 'r2': {'b'}})
    assert result['course_suggestion_gains'] == result['course_suggestion_losses'] == 1
    assert result['requested_section_gains'] == result['requested_section_losses'] == 1
    assert result['new_section_to_other'] == result['other_to_new_section'] == 1
    with pytest.raises(ValueError, match='ordered'):
        transitions(before, after.iloc[::-1], {'r1': {'a'}, 'r2': {'b'}})

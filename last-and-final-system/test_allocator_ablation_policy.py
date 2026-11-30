"""Research ablations must leave the default tree policy and hard checks intact."""
import pytest

from joint_stage import Resource, propose


def request(rid='a', prediction='another section', **extra):
    return dict(request_id=rid, term_code=202710, semester_type='fall', class_level='E4',
                technical_elective=False, requested_crn='100', prediction=prediction,
                submitted_at='2026-04-29 09:00:00', **extra)


def option(crn, **extra):
    return dict(request_id='a', term_code=202710, crn=crn, hard_failure=False, clash=False,
                section_resource='sec:'+crn, room_resources=['room:'+crn], **extra)


def resources():
    return {prefix+crn: Resource(remaining=1) for prefix in ['sec:', 'room:'] for crn in ['100', '101']}


def test_tree_off_removes_section_routing_without_changing_known_preference():
    args = (202710, [request()], [option('100'), option('101')], resources())
    selected = propose(*args, resource_term_code=202710)
    tree_off = propose(*args, resource_term_code=202710, use_tree_decisions=False)
    assert selected['proposals'][0]['crn'] == '101'
    assert tree_off['proposals'][0]['crn'] == '100'
    assert tree_off['tree_category_departures'] == []


@pytest.mark.parametrize('prediction', ['rejected', 'new section', None])
def test_tree_off_does_not_use_category_gates_but_retains_explicit_review_holds(prediction):
    args = (202710, [request(prediction=prediction)], [option('100')], resources())
    opened = propose(*args, resource_term_code=202710, use_tree_decisions=False)
    held = propose(*args, resource_term_code=202710, use_tree_decisions=False,
                   review_holds={'a': 'Tree-origin review hold retained only for controlled comparison'})
    assert len(opened['proposals']) == 1
    assert held['proposals'] == []
    assert 'controlled comparison' in held['staff_review']['a']


def test_tree_off_preserves_hard_failure_room_limits_and_held_registration_review():
    hard = option('100'); hard['hard_failure'] = True
    limits = resources(); limits['room:101'] = Resource(remaining=0)
    out = propose(202710, [request(prediction=None)], [hard, option('101')], limits,
                  resource_term_code=202710, use_tree_decisions=False)
    assert out['proposals'] == []
    held = propose(202710, [request(prediction=None, already_registered_crn='100')], [option('100')], resources(),
                   resource_term_code=202710, use_tree_decisions=False)
    assert held['proposals'] == []
    assert 'supplied timetable' in held['staff_review']['a']


def test_tree_off_preserves_unknown_class_and_advisory_clash_priority():
    unknown = request(prediction=None); unknown.update(class_level=None, semester_type='spring')
    out = propose(202710, [unknown], [option('100')], resources(), resource_term_code=202710, use_tree_decisions=False)
    assert not out['proposals']
    rows = [request(), dict(request('b'), class_level='E4', submitted_at='2026-04-29 09:01:00')]
    clash = option('100'); clash['clash'] = True
    clear = dict(option('100'), request_id='b')
    out = propose(202710, rows, [clash, clear], resources(), resource_term_code=202710, use_tree_decisions=False)
    assert [o['request_id'] for o in out['proposals']] == ['b']

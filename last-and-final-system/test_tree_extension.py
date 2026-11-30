from dataclasses import dataclass

import pandas as pd
import pytest

import system
from joint_stage import Resource
from tree_routes import route_requests


@dataclass
class Rule:
    rule:str='R5'
    status:str='PASS'
    violated:bool=False


class Config:
    def mode(self,key):return 'warn' if key=='R5' else 'off' if key=='R3' else 'hard'


class Checker:
    config=Config()
    confirmed_fall_timetable=True
    def __init__(self,rows,clashes=None):
        self._requests={r['request_id']:{'term_code':202710} for r in rows}
        self.clashes=clashes or {}
    def check(self,rid,crn,stop_on_fail=False):
        clash=self.clashes.get(rid,False)
        return [Rule(status='WARN' if clash is not False else 'PASS',violated=clash is True)]


def request(rid,prediction='requested section',crn='100',any_section=False,level='E4',student=None,minute=0):
    return dict(request_id=rid,term_code=202710,prediction=prediction,requested_crn=crn,any_section=any_section,
        semester_type='fall',class_level=level,technical_elective=False,course='C',student=student or rid,
        submitted_at=f'2026-04-29 09:{minute:02}:00')


def option(rid,crn,start=540,end=600):
    return dict(request_id=rid,term_code=202710,crn=crn,section_resource='section:'+crn,
                room_resources=['room:'+crn],proposal_meeting_versions=[[('M',start,end)]])


def resources(crns,remaining=1):
    result={}
    for crn in crns:
        result['section:'+crn]=Resource(remaining=remaining,occupied=0,capacity=remaining,balance_group='C')
        result['room:'+crn]=Resource(remaining=remaining)
    return result


def run(monkeypatch,rows,opts,limits,**kwargs):
    monkeypatch.setattr(system,'predict',lambda features:pd.Series({r['request_id']:r['prediction'] for r in rows}).reindex(features.index))
    checker=Checker(rows,kwargs.pop('clashes',None))
    return system.run_system(term_code=202710,checker=checker,features=pd.DataFrame(index=[r['request_id'] for r in rows]),
        requests=rows,options=opts,resources=limits,resource_term_code=202710,**kwargs)


@pytest.mark.parametrize('label',['requested section','another section','rejected','new section'])
def test_any_section_is_a_joker_regardless_of_original_tree_category(label):
    routes=route_requests([request('j',label,crn='',any_section=True)])
    assert routes=={'j':'joker'}
    assert route_requests([request('unknown',label,crn='')])['unknown']==label


@pytest.mark.parametrize('label',['requested section','another section','rejected','new section'])
def test_joker_is_allocated_without_changing_original_prediction_or_keeping_a_new_section_flag(monkeypatch,label):
    row=request('j',label,crn='',any_section=True)
    out=run(monkeypatch,[row],[option('j','100')],resources(['100']))
    assert [o['request_id'] for o in out['proposals']]==['j']
    assert out['tree_predictions']['j']==label
    assert out['tree_extension']['requested_stage_request_ids']==[]
    assert out['tree_extension']['allocator_input_request_ids']==['j']
    assert not out['new_section_recommendations'] and not out['staff_review']


def test_allocator_gets_only_alternatives_and_jokers_after_fixed_seat_reservations(monkeypatch):
    rows=[request('r'),request('a','another section',minute=1),request('j','rejected',crn='',any_section=True,minute=2),
          request('d','rejected',crn='102'),request('n','new section',crn='103')]
    opts=[option('r','100'),option('a','100'),option('a','101'),option('j','100'),option('j','101'),option('d','102'),option('n','103')]
    limits=resources(['100','101','102','103'],remaining=2)
    actual=system.propose;seen=[]
    def spy(term,requests,options,resources,**kwargs):
        seen.append((requests,options,resources))
        return actual(term,requests,options,resources,**kwargs)
    monkeypatch.setattr(system,'propose',spy)
    out=run(monkeypatch,rows,opts,limits)
    assert len(seen)==1
    assert {r['request_id'] for r in seen[0][0]}=={'a','j'}
    assert seen[0][2]['section:100'].remaining==1
    assert {o['crn'] for o in seen[0][1] if o['request_id']=='a'}=={'101'}
    assert out['tree_predictions']['j']=='rejected'
    assert out['tree_extension']['routes']['j']=='joker'
    assert out['new_section_recommendations']==[dict(request_id='n',course='C',unmet_demand=1,staff_confirmation_required=True)]
    assert {o['request_id'] for o in out['proposals']}=={'r','a','j'}
    assert set(out['staff_review'])=={'d','n'}
    assert sum(out['tree_extension']['route_counts'].values())==len(rows)


def test_requested_reservation_precedes_a_higher_priority_joker_as_user_instructed(monkeypatch):
    rows=[request('r',level='E1'),request('j','new section',any_section=True,minute=1)]
    out=run(monkeypatch,rows,[option('r','100'),option('j','100')],resources(['100']))
    assert [o['request_id'] for o in out['proposals']]==['r']
    assert 'j' in out['staff_review']
    assert out['new_section_recommendations']==[]


def test_another_section_never_falls_back_to_the_requested_crn(monkeypatch):
    out=run(monkeypatch,[request('a','another section')],[option('a','100')],resources(['100']))
    assert not out['proposals'] and 'a' in out['staff_review']
    assert out['tree_extension']['allocator_input_request_ids']==['a']


def test_multiple_requested_crns_do_not_create_any_section_permission(monkeypatch):
    row=request('r',crn='');row['requested_crns']=['100','101']
    out=run(monkeypatch,[row],[option('r','100'),option('r','101')],resources(['100','101']))
    assert not out['proposals']
    assert out['tree_extension']['allocator_input_request_ids']==[]
    assert 'No single requested CRN' in out['staff_review']['r']


def test_approved_extra_seat_is_consumed_once_by_requested_reservation(monkeypatch):
    rows=[request('r'),request('j','another section',any_section=True,minute=1)]
    limits=resources(['100'],remaining=2)
    limits['section:100']=Resource(remaining=0,occupied=5,capacity=5,balance_group='C')
    out=run(monkeypatch,rows,[option('r','100'),option('j','100')],limits,
        approved_section_expansions={'section:100':1},historical_course_limits={'C':1})
    assert [o['request_id'] for o in out['proposals']]==['r']
    assert [o['request_id'] for o in out['historical_expansion_scenario']['proposals']]==['r']


def test_allocator_avoids_overlap_with_a_fixed_requested_recommendation(monkeypatch):
    rows=[request('r',student='same'),request('a','another section',crn='200',student='same',minute=1)]
    opts=[option('r','100'),option('a','201',570,630),option('a','202',600,660)]
    out=run(monkeypatch,rows,opts,resources(['100','201','202']))
    assert {o['request_id']:o['crn'] for o in out['proposals']}=={'r':'100','a':'202'}
    assert out['combined_timetable']['students_with_overlaps']==0


@pytest.mark.parametrize('fixed_has_existing_clash',[False,True])
def test_one_fixed_request_affected_by_two_new_overlaps_is_counted_once(monkeypatch,fixed_has_existing_clash):
    rows=[request('r',student='same'),request('a','another section',crn='200',student='same',minute=1),
          request('b','another section',crn='300',student='same',minute=2)]
    opts=[option('r','100'),option('a','201',555,570),option('b','301',570,585)]
    out=run(monkeypatch,rows,opts,resources(['100','201','301']),clashes={'r':fixed_has_existing_clash})
    assert len(out['proposals'])==3
    assert len(out['combined_timetable']['requests_with_overlaps'])==3
    assert out['advisory_clash_priority']['minimum_clashing_requests']==3


def test_unknown_cross_stage_meeting_comparison_stays_unknown(monkeypatch):
    rows=[request('r',student='same'),request('a','another section',crn='200',student='same',minute=1)]
    unknown=option('a','201');unknown['proposal_meeting_versions']=[None]
    out=run(monkeypatch,rows,[option('r','100'),unknown],resources(['100','201']))
    assert [o['request_id'] for o in out['proposals']]==['r']
    assert 'clash status' in out['staff_review']['a']


def test_unresolved_requested_tie_holds_capacity_until_staff_decide(monkeypatch):
    rows=[request('r1'),request('r2'),request('j','another section',any_section=True,minute=1)]
    rows[0]['submitted_at']=rows[1]['submitted_at']=None
    out=run(monkeypatch,rows,[option(r['request_id'],'100') for r in rows],resources(['100']))
    assert not out['proposals']
    assert len(out['pending_tie_proposals'])==1
    assert out['tree_extension']['requested_resource_reservations']['section:100']==1
    assert out['optimizer_diagnostics']['placement_upper_bound']==1
    assert out['rerun_after_tie_decision']


@pytest.mark.parametrize('wrong_part',['request','option'])
def test_reservation_stage_cannot_accept_another_semester(wrong_part):
    from tree_extension import extend_tree
    row=request('r');opt=option('r','100')
    if wrong_part=='request':row['term_code']=202620
    else:opt['term_code']=202620
    with pytest.raises(ValueError,match='declared semester'):
        extend_tree(202710,[row],[opt],resources(['100']),resource_term_code=202710)


def test_staff_fixed_override_is_separate_from_tree_credit_and_never_enters_allocator(monkeypatch):
    out=run(monkeypatch,[request('r','rejected')],[option('r','100')],resources(['100']),manual_choices={'r':'100'})
    assert out['tree_predictions']['r']=='rejected'
    assert out['tree_extension']['allocator_input_request_ids']==[]
    assert out['tree_extension']['staff_override_suggestions']==1
    assert out['tree_extension']['requested_section_suggestions']==0
    assert out['tree_category_departures'][0]['reason']=='Explicit staff section choice'


def test_other_registration_code_of_same_shared_class_is_not_another_section():
    from tree_routes import allowed_by_route
    row=request('a','another section',crn='11461')
    assert not allowed_by_route(row,{'crn':'11506'},'another section')
    assert allowed_by_route(row,{'crn':'11507'},'another section')

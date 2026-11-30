from dataclasses import dataclass
from types import SimpleNamespace

import pandas as pd
import pytest

import system
from advisory_clashes import prepare as prepare_advisory
from capsis_allocation import Candidate, Resource
from capsis_model.feasibility.types import Meeting, Section, Student, Request, TermData, Option
from proposal_timetables import prepare, report


@dataclass
class Rule:
    rule: str = 'R5'
    status: str = 'PASS'
    violated: bool = False


class Config:
    def mode(self,key):
        return 'warn' if key=='R5' else 'off' if key=='R3' else 'hard'


class Checker:
    config=Config()
    confirmed_fall_timetable=True
    def __init__(self,requests,sections,held=()):
        self.rows={r['request_id']:r for r in requests}
        self._requests={rid:{'term_code':202710} for rid in self.rows}
        self.term=TermData(sections=sections)
        self.held=held
    def check(self,*args,**kwargs):
        return [Rule()]
    def request(self,rid):
        r=self.rows[rid]
        return Request(id=rid,student=Student(id=r['student'],registrations=self.held,
            registrations_source='request_time'),course=r['course'],requested_crn=r['requested_crn']),self.term
    def option(self,request,term,crn):
        return Option('REQ',term.sections[str(crn)])


def request(rid,student,crn,level='E4',minute=0):
    return dict(request_id=rid,term_code=202710,student=student,course='EECE '+crn,
        requested_crn=crn,semester_type='fall',class_level=level,technical_elective=None,
        submitted_at=f'2026-04-29 09:{minute:02}:00')


def section(crn,start,end):
    return Section(crn=crn,course='EECE '+crn,meetings=(Meeting('M',start,end),))


def run(monkeypatch,requests,sections,choices=None,held=(),prediction='requested section'):
    monkeypatch.setattr(system,'predict',lambda f:pd.Series(prediction,index=f.index))
    options=[];resources={}
    for r in requests:
        for crn in (choices or {}).get(r['request_id'],[r['requested_crn']]):
            options.append(dict(request_id=r['request_id'],term_code=202710,crn=crn,
                section_resource='section:'+crn,room_resources=['room:'+crn]))
            resources['section:'+crn]=Resource(remaining=1)
            resources['room:'+crn]=Resource(remaining=1)
    return system.run_system(term_code=202710,checker=Checker(requests,sections,held),
        features=pd.DataFrame(index=[r['request_id'] for r in requests]),requests=requests,
        options=options,resources=resources,resource_term_code=202710)


def test_individually_clear_options_that_overlap_each_other_are_advisory_and_visible(monkeypatch):
    rows=[request('a','same','100'),request('b','same','200',minute=1)]
    out=run(monkeypatch,rows,{'100':section('100',540,600),'200':section('200',570,630)})
    assert len(out['proposals'])==2  # Clashes are advisory, not a hard exclusion.
    assert out['combined_timetable']['students_with_overlaps']==1
    assert out['combined_timetable']['requests_with_overlaps']==['a','b']
    assert all(o['feasibility_rules'][0]['status']=='PASS' for o in out['proposals'])
    assert all(o['effective_clash'] for o in out['proposals'])
    assert all('advisory overlap' in out['staff_review'][rid] for rid in ['a','b'])


def test_joint_clash_priority_can_select_a_nonoverlapping_allowed_alternative(monkeypatch):
    rows=[request('a','same','100'),dict(request('b','same','200',minute=1),any_section=True)]
    sections={'100':section('100',540,600),'200':section('200',570,630),'201':section('201',630,690)}
    out=run(monkeypatch,rows,sections,{'b':['200','201']},
            prediction={'a':'requested section','b':'another section'})
    assert {o['request_id']:o['crn'] for o in out['proposals']}=={'a':'100','b':'201'}
    assert out['combined_timetable']['students_with_overlaps']==0


@pytest.mark.parametrize('other_level,winner',[('E4','c'),('E1','b')])
def test_joint_clash_reduces_priority_before_submission_time_but_after_e4_priority(monkeypatch,other_level,winner):
    rows=[request('a','same','100'),request('b','same','200',minute=1),
          request('c','other','200',level=other_level,minute=2)]
    out=run(monkeypatch,rows,{'100':section('100',540,600),'200':section('200',570,630)})
    assert {o['request_id'] for o in out['proposals']}=={'a',winner}


@pytest.mark.parametrize('versions',[[None],[[('M',570,630)],[('T',570,630)]]])
def test_missing_or_disagreeing_versions_stay_unknown(versions):
    rows=[dict(request('a','same','100')),dict(request('b','same','200'))]
    options=[dict(request_id='a',crn='100',proposal_meeting_versions=[[('M',540,600)]]),
             dict(request_id='b',crn='200',proposal_meeting_versions=versions)]
    pairs=prepare(SimpleNamespace(),rows,options)
    result=report(options,pairs)
    assert result['students_with_overlaps']==0
    assert result['students_with_unknown_pairs']==1


def test_checker_held_requested_section_is_detected_for_alternative_prediction(monkeypatch):
    rows=[request('a','same','100')]
    sections={'100':section('100',540,600),'101':section('101',630,690)}
    out=run(monkeypatch,rows,sections,{'a':['100','101']},held=(sections['100'],),prediction='another section')
    assert not out['proposals']
    assert out['requested_section_in_timetable']=={'a':'100'}


@pytest.mark.parametrize('already_clashing',[False,True])
def test_a_request_clashing_with_two_others_counts_once(already_clashing):
    options=[dict(request_id=rid,crn=str(i),clash=already_clashing if i==0 else False)
             for i,rid in enumerate(['a','b','c'])]
    candidates=[Candidate(request=o['request_id'],resources={'seat'+str(i):1},
        priority=int(not o['clash'])) for i,o in enumerate(options)]
    resources={'seat'+str(i):Resource(remaining=1) for i in range(3)}
    pairs=[dict(a=['a','0'],b=[rid,str(i)],status='overlap') for i,rid in enumerate(['b','c'],1)]
    _,_,_,diagnostic=prepare_advisory(candidates,options,resources,pairs)
    assert diagnostic['minimum_clashing_requests']==3

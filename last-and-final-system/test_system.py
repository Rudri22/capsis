from dataclasses import dataclass

import pandas as pd

import system
from joint_stage import Resource
from candidate_evidence import RoomEvidence, SeatEvidence


@dataclass
class Rule:
    rule: str
    status: str
    violated: bool


class Config:
    def mode(self, key):
        return "warn" if key == "R5" else "off" if key == "R3" else "hard"


class Checker:
    config = Config()
    confirmed_fall_timetable = True
    _requests = {"a": {"term_code": 202710}, "b": {"term_code": 202710}}

    def check(self, request, option, stop_on_fail=False):
        return [Rule("R5", "WARN" if request == "a" else "PASS", request == "a")]


def test_precheck_then_tree_then_joint_allocation(monkeypatch):
    calls = []
    def tree(features):
        calls.append("tree")
        return pd.Series(["requested section", "requested section"], index=features.index)
    monkeypatch.setattr(system, "predict", tree)
    requests = [{"request_id": rid, "term_code": 202710, "requested_crn": "100",
                 "semester_type": "spring", "class_level": "E4", "technical_elective": False}
                for rid in ("a", "b")]
    options = [{"request_id": rid, "term_code": 202710, "crn": "100",
                "section_resource": "sec", "room_resources": ["room"]} for rid in ("a", "b")]
    result = system.run_system(term_code=202710, checker=Checker(),
        features=pd.DataFrame(index=["a", "b"]), requests=requests, options=options,
        resources={"sec": Resource(remaining=1), "room": Resource(remaining=1)}, resource_term_code=202710)
    assert calls == ["tree"]
    assert result["tree_predictions"]["a"] == "requested section"
    assert result["proposals"][0]["request_id"] == "b"
    assert "a" in result["staff_review"]


def test_full_section_proposes_increase_without_allocating(monkeypatch):
    monkeypatch.setattr(system, "predict", lambda f: pd.Series(["requested section"], index=f.index))
    requests = [{"request_id": "b", "term_code": 202710, "requested_crn": "100", "course": "EECE 123",
                 "semester_type": "spring", "class_level": "E4", "technical_elective": False}]
    options = [{"request_id": "b", "term_code": 202710, "crn": "100",
                "section_resource": "sec", "room_resources": ["room"],
                "seat_evidence": SeatEvidence(30, 30, (RoomEvidence("lecture", 2),))}]
    result = system.run_system(term_code=202710, checker=Checker(),
        features=pd.DataFrame(index=["b"]), requests=requests, options=options,
        resources={"sec": Resource(remaining=0), "room": Resource(remaining=2)}, resource_term_code=202710)
    assert not result["proposals"]
    assert result["capacity_increase_requests"][0]["staff_approval_required"]


def test_advisory_clash_and_unverified_groups_are_reported(monkeypatch):
    monkeypatch.setattr(system, 'predict', lambda f: pd.Series(['requested section'], index=f.index))
    requests=[{'request_id':'a','term_code':202710,'requested_crn':'100','semester_type':'fall',
               'class_level':'E4','technical_elective':False}]
    options=[{'request_id':'a','term_code':202710,'crn':'100','section_resource':'sec',
              'room_resources':['unverified-lab-groups:100:0']}]
    out=system.run_system(term_code=202710,checker=Checker(),features=pd.DataFrame(index=['a']),
        requests=requests,options=options,resources={'sec':Resource(remaining=1),
        'unverified-lab-groups:100:0':Resource(remaining=1)},resource_term_code=202710)
    assert out['student_actions'][0]['request_id']=='a'
    assert out['group_scheduling_reviews'][0]['request_id']=='a'


def test_odd_lab_enrollment_is_an_advisory_not_a_fabricated_pair(monkeypatch):
    monkeypatch.setattr(system, 'predict', lambda f: pd.Series(['requested section'], index=f.index))
    requests=[{'request_id':'b','term_code':202710,'requested_crn':'100','semester_type':'fall',
               'class_level':'E4','technical_elective':False,'is_lab':True}]
    options=[{'request_id':'b','term_code':202710,'crn':'100','section_resource':'sec','room_resources':['room']}]
    out=system.run_system(term_code=202710,checker=Checker(),features=pd.DataFrame(index=['b']),
        requests=requests,options=options,resources={'sec':Resource(remaining=3,occupied=6,capacity=10),
        'room':Resource(remaining=3)},resource_term_code=202710)
    assert out['lab_pairing_notices'][0]['estimated_section_enrollment']==7
    assert 'not verified' in out['lab_pairing_notices'][0]['reason']


def test_explicit_model_artifact_is_passed_to_predictor(monkeypatch):
    seen = []
    def tree(features, artifact_path):
        seen.append(artifact_path)
        return pd.Series(["rejected"], index=features.index)
    monkeypatch.setattr(system, "predict", tree)
    requests = [{"request_id": "b", "term_code": 202710, "requested_crn": "100",
                 "semester_type": "spring", "class_level": "E4", "technical_elective": False}]
    result = system.run_system(term_code=202710, checker=Checker(), features=pd.DataFrame(index=["b"]),
        requests=requests, options=[], resources={}, resource_term_code=202710, model_artifact="tree_34_inputs.joblib")
    assert seen == ["tree_34_inputs.joblib"]
    assert "b" in result["staff_review"]


def test_missing_e1_timetable_stays_unknown(monkeypatch):
    monkeypatch.setattr(system, "predict", lambda f: pd.Series(["requested section"], index=f.index))
    class UnknownChecker(Checker):
        def check(self, request, option, stop_on_fail=False):
            return [Rule("R5", "WARN", False)]
    requests = [{"request_id":"a", "term_code":202710, "requested_crn":"100", "semester_type":"fall",
                 "class_level":"E1", "technical_elective":False, "timetable_status":"missing"}]
    options = [{"request_id":"a", "term_code":202710, "crn":"100", "section_resource":"sec", "room_resources":["room"]}]
    result = system.run_system(term_code=202710, checker=UnknownChecker(), features=pd.DataFrame(index=['a']),
        requests=requests, options=options, resources={"sec":Resource(remaining=1),"room":Resource(remaining=1)},
        resource_term_code=202710)
    assert not result['proposals']
    assert 'a' in result['staff_review']


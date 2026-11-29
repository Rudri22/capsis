import sys
from pathlib import Path

import pandas as pd

root = Path(__file__).parent
sys.path[:0] = [str(root/'pr53'/'web'), str(root.parent/'work'/'fall_private'/'pinned'/'model')]
import capsis_allocation
from confirmed_fall_checker import ConfirmedFallChecker
from capsis_model.feasibility import load_config


def test_confirmed_no_fixed_course_does_not_hide_observed_no_clash(tmp_path):
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'12828','course':'PHIL 200A'},
                  {'term_code':'202710','student':'S1','crn':'200','course':'MATH 201'}]).to_csv(
        tmp_path/'fall_user_request_time_enrollments.csv',index=False)
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201',
                   'days':'T','start_minute':600,'end_minute':660}]).to_csv(
        tmp_path/'fall_user_request_time_meetings.csv',index=False)
    pd.DataFrame([{'request_id':'r1','option_id':'100','clash_minutes':'0'}]).to_csv(
        tmp_path/'fall_strict_option_clashes.csv',index=False)
    requests=pd.DataFrame([{'request_id':'r1','term_code':202710,'student':'S1','course':'EECE 210','requested_crn':'100'}])
    sections=pd.DataFrame([{'term_code':202710,'crn':'100','course':'EECE 210','days':'M','start_minute':630,'end_minute':690}])
    tables={'requests':requests,'sections':sections,'meetings':None,'enrollments':None,'enrollment_meetings':None,'overrides':None}
    checker=ConfirmedFallChecker(tables,config=load_config().with_modes(R3='off',R5='warn'),timetable_dir=tmp_path)
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='PASS' and not rule.violated
    checker.strict_fall_clashes.iloc[0]=float('nan')
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='WARN' and not rule.violated


def test_user_timetable_used_without_claiming_unverified_completeness(tmp_path):
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201'}]).to_csv(
        tmp_path/'fall_user_request_time_enrollments.csv',index=False)
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201',
                   'days':'M','start_minute':600,'end_minute':660}]).to_csv(
        tmp_path/'fall_user_request_time_meetings.csv',index=False)
    requests = pd.DataFrame([{'request_id':'r1','term_code':202710,'student':'S1','course':'EECE 210',
                              'requested_crn':'100','has_petition':False}])
    sections = pd.DataFrame([{'term_code':202710,'crn':'100','course':'EECE 210',
                              'days':'M','start_minute':630,'end_minute':690}])
    tables={'requests':requests,'sections':sections,'meetings':None,'enrollments':None,
            'enrollment_meetings':None,'overrides':None}
    checker=ConfirmedFallChecker(tables, config=load_config().with_modes(R3='off',R5='warn'),
                                 timetable_dir=tmp_path)
    results={x.rule:x for x in checker.check('r1','100')}
    assert results['R3'].status == 'SKIP'
    assert results['R2'].status == 'WARN'
    assert results['R5'].status == 'WARN' and results['R5'].violated
    checker.robust_fall_no_overlap.add(('r1','100'))
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='WARN' and rule.violated
    checker.robust_fall_no_overlap.clear()
    checker.strict_fall_clashes=pd.Series([float('nan')],index=pd.MultiIndex.from_tuples([('r1','100')]))
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='WARN' and not rule.violated
    checker.robust_fall_known_overlap.add(('r1','100'))
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='WARN' and rule.violated


def test_training_reconstruction_cannot_be_claimed_as_confirmed_clash(tmp_path):
    fall=tmp_path/'fall'; fall.mkdir()
    hist=tmp_path/'history'; hist.mkdir()
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201'}]).to_csv(
        fall/'fall_user_request_time_enrollments.csv',index=False)
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201',
                   'days':'M','start_minute':600,'end_minute':660}]).to_csv(
        fall/'fall_user_request_time_meetings.csv',index=False)
    pd.DataFrame([{'term_code':'202620','student':'S1','crn':'200','course':'MATH 201'}]).to_csv(
        hist/'schedules_without_granted_sections.csv',index=False)
    pd.DataFrame([{'term_code':'202620','student':'S1','crn':'200','days':'M',
                   'start_minute':600,'end_minute':660}]).to_csv(
        hist/'meetings_without_granted_sections.csv',index=False)
    requests=pd.DataFrame([{'request_id':'r1','term_code':202620,'student':'S1','course':'EECE 210',
                            'requested_crn':'100','has_petition':False}])
    sections=pd.DataFrame([{'term_code':202620,'crn':'100','course':'EECE 210',
                            'days':'M','start_minute':630,'end_minute':690}])
    tables={'requests':requests,'sections':sections,'meetings':None,'enrollments':None,
            'enrollment_meetings':None,'overrides':None}
    checker=ConfirmedFallChecker(tables,config=load_config().with_modes(R3='off',R5='warn'),
                                 timetable_dir=fall,historical_dir=hist)
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='WARN' and not rule.violated
    assert 'verified request-time timetable' in rule.missing


def test_no_clash_cannot_be_confirmed_without_strict_meeting_check(tmp_path):
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201'}]).to_csv(
        tmp_path/'fall_user_request_time_enrollments.csv',index=False)
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201',
                   'days':'T','start_minute':600,'end_minute':660}]).to_csv(
        tmp_path/'fall_user_request_time_meetings.csv',index=False)
    requests=pd.DataFrame([{'request_id':'r1','term_code':202710,'student':'S1','course':'EECE 210',
                            'requested_crn':'100','has_petition':False}])
    sections=pd.DataFrame([{'term_code':202710,'crn':'100','course':'EECE 210',
                            'days':'M','start_minute':630,'end_minute':690}])
    tables={'requests':requests,'sections':sections,'meetings':None,'enrollments':None,
            'enrollment_meetings':None,'overrides':None}
    checker=ConfirmedFallChecker(tables,config=load_config().with_modes(R3='off',R5='warn'),timetable_dir=tmp_path)
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='WARN' and not rule.violated
    checker.robust_fall_no_overlap.add(('r1','100'))
    rule=next(r for r in checker.check('r1','100') if r.rule=='R5')
    assert rule.status=='PASS' and not rule.violated
    assert 'available timetable versions' in rule.detail


def test_robust_evidence_requires_complete_manifest(tmp_path):
    import pytest
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201'}]).to_csv(
        tmp_path/'fall_user_request_time_enrollments.csv',index=False)
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'MATH 201',
                   'days':'T','start_minute':600,'end_minute':660}]).to_csv(
        tmp_path/'fall_user_request_time_meetings.csv',index=False)
    (tmp_path/'fall_robust_clash_diagnostic.csv').write_text('request_id,option_id,diagnostic_status\n')
    (tmp_path/'fall_robust_clash_manifest.json').write_text('{}')
    requests=pd.DataFrame([{'request_id':'r1','term_code':202710,'student':'S1','course':'EECE 210'}])
    tables={'requests':requests,'sections':pd.DataFrame(),'meetings':None,'enrollments':None,
            'enrollment_meetings':None,'overrides':None}
    with pytest.raises(ValueError,match='Incomplete robust clash evidence manifest'):
        ConfirmedFallChecker(tables,config=load_config().with_modes(R3='off',R5='warn'),timetable_dir=tmp_path)


def test_existing_section_can_be_proposed_as_advisory_course_switch(tmp_path):
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'EECE 210'}]).to_csv(
        tmp_path/'fall_user_request_time_enrollments.csv',index=False)
    pd.DataFrame([{'term_code':'202710','student':'S1','crn':'200','course':'EECE 210',
                   'days':'M','start_minute':600,'end_minute':660}]).to_csv(
        tmp_path/'fall_user_request_time_meetings.csv',index=False)
    requests=pd.DataFrame([{'request_id':'r1','term_code':202710,'student':'S1','course':'EECE 210',
                            'requested_crn':'100','has_petition':False}])
    sections=pd.DataFrame([{'term_code':202710,'crn':'100','course':'EECE 210',
                            'days':'T','start_minute':630,'end_minute':690},
                           {'term_code':202710,'crn':'200','course':'EECE 210',
                            'days':'M','start_minute':600,'end_minute':660}])
    tables={'requests':requests,'sections':sections,'meetings':None,'enrollments':None,
            'enrollment_meetings':None,'overrides':None}
    checker=ConfirmedFallChecker(tables,config=load_config().with_modes(R3='off',R5='warn'),timetable_dir=tmp_path)
    req,term=checker.request('r1')
    proposed=checker.option(req,term,'100')
    assert proposed.replaces=='200'
    r2=next(r for r in checker.check('r1','100') if r.rule=='R2')
    assert r2.status=='WARN' and not r2.violated
    same=next(r for r in checker.check('r1','200') if r.rule=='R2')
    assert same.status=='FAIL' and same.violated


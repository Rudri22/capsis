import numpy as np
import pandas as pd
import pytest

from course_identity import merge_course_features, course_key, section_key, group_allocator_resources
from joint_stage import Resource, propose


def example():
    requests = pd.DataFrame([dict(request_id=str(i),term_code='202610',course='EECE 503P' if i<13 else 'EECE 798S') for i in range(23)])
    sections = pd.DataFrame([dict(term_code='202610',course='EECE 503P',crn='13169',public_limit='18'),
                             dict(term_code='202610',course='EECE 798S',crn='13171',public_limit='10')])
    table = pd.DataFrame(dict(term_code=[202610,202610],course=['EECE 503P','EECE 798S'],
        student=['a','b'],decision=['requested section','another section'],
        sections_of_course=[1.,1.],course_total_requests_per_seat=[13/18,1.],course_unmet_room=[-7.,-10.],
        asked_section_registered_requesters=[1.9,.3]),index=['first','second'])
    return table,requests,sections


def test_shared_course_pools_all_source_requests_without_changing_identities_labels_or_code_inputs():
    table,requests,sections=example()
    got,audit=merge_course_features(table,requests,sections)
    assert got.course_total_requests_per_seat.tolist()==[23/28,23/28]
    assert got.course_unmet_room.tolist()==[3.,3.]
    assert got.sections_of_course.tolist()==[1.,1.]
    unchanged=['term_code','course','student','decision','asked_section_registered_requesters']
    pd.testing.assert_frame_equal(got[unchanged],table[unchanged])
    assert audit[0]['all_source_requests']==23 and audit[0]['selected_requests']==2
    assert audit[0]['shared_room_space']==20


def test_shared_course_preserves_unknown_room_space_and_is_term_scoped():
    table,requests,sections=example();table.loc['first','course_unmet_room']=np.nan
    got,_=merge_course_features(table,requests,sections)
    assert pd.isna(got.loc['first','course_unmet_room'])
    assert course_key('202520','EECE 503P')=='EECE 503P'
    assert course_key('202710','EECE 503P')==course_key('202710','EECE 798S')
    assert section_key('202710','11461')==section_key('202710','11506')
    assert section_key('202710','11461')!=section_key('202710','11462')


def test_inconsistent_approved_demand_or_missing_registration_quota_is_not_guessed():
    table,requests,sections=example();table.loc['first','course_total_requests_per_seat']=99
    with pytest.raises(ValueError,match='demand'):
        merge_course_features(table,requests,sections)
    table,requests,sections=example();sections.loc[0,'public_limit']=''
    with pytest.raises(ValueError,match='published limits'):
        merge_course_features(table,requests,sections)


def shared_resources():
    resources={'section:11461':Resource(remaining=0,occupied=17,capacity=17,balance_group='EECE 503P'),
               'section:11506':Resource(remaining=1,occupied=9,capacity=10,balance_group='EECE 798S'),
               'room:M':Resource(remaining=19),'room:W':Resource(remaining=19)}
    rooms={k:dict(members=['11461','11506'],physical_capacity=45,protected_background=26) for k in ['room:M','room:W']}
    return resources,rooms


def test_shared_class_has_one_balance_resource_without_pooling_its_registration_seats():
    resources,rooms=shared_resources()
    got,courses=group_allocator_resources('202710',resources,rooms)
    assert set(got)==set(resources)
    for key in got:
        assert got[key].remaining==resources[key].remaining
        assert got[key].extra_limit==resources[key].extra_limit
    assert got['section:11461'].balance_group is None
    assert got['section:11506'].balance_group is None
    assert sum(r.balance_group is not None for r in got.values())==1
    assert got['room:M'].occupied==26 and got['room:M'].capacity==45
    assert courses['section:11461']==courses['section:11506']=='EECE 503P / EECE 798S'


def test_shared_class_keeps_exact_section_expansion_authority_and_separate_review_scenario():
    original,rooms=shared_resources();resources,courses=group_allocator_resources('202710',original,rooms)
    requests=[dict(request_id=rid,term_code='202710',semester_type='fall',class_level='E4',technical_elective=False,
        requested_crn=crn,prediction='requested section',submitted_at=f'2026-04-29 09:0{i}:00') for i,(rid,crn) in enumerate([('a','11461'),('b','11506')])]
    options=[dict(request_id=r['request_id'],term_code='202710',crn=r['requested_crn'],hard_failure=False,clash=False,
                  section_resource='section:'+r['requested_crn'],room_resources=['room:M','room:W']) for r in requests]
    out=propose('202710',requests,options,resources,resource_term_code='202710',section_course_groups=courses,
                historical_course_limits={'EECE 503P / EECE 798S':2})
    assert [r['request_id'] for r in out['proposals']]==['b']
    assert len(out['historical_expansion_scenario']['proposals'])==2
    approved=propose('202710',requests,options,resources,resource_term_code='202710',section_course_groups=courses,
                     approved_section_expansions={'section:11461':1})
    assert len(approved['proposals'])==2


def test_grouped_input_validation_does_not_allow_unrelated_feature_or_label_changes(tmp_path,monkeypatch):
    import json,hashlib
    import course_identity
    from validate_updated_inputs import load_updated
    original,requests,sections=example()
    original.loc['unrelated']=original.loc['first']
    original.loc['unrelated','course']='OTHER'
    updated,_=merge_course_features(original,requests,sections)
    sources=tmp_path/'training_sources';sources.mkdir()
    requests.to_csv(sources/'requests.csv',index=False)
    monkeypatch.setattr(course_identity,'archived_sections',lambda root:sections)
    def save(frame):
        frame.to_pickle(tmp_path/'training_updated.pkl')
        manifest=dict(inputs={},course_groups_sha256=course_identity.config_digest(),
            outputs={name:hashlib.sha256((tmp_path/name).read_bytes()).hexdigest() for name in ['training_updated.pkl','training_sources/requests.csv']})
        (tmp_path/'manifest.json').write_text(json.dumps(manifest))
    save(updated)
    pd.testing.assert_frame_equal(load_updated(tmp_path,'training',original,tmp_path),updated)
    bad=updated.copy();bad.loc['unrelated','course_unmet_room']=999
    save(bad)
    with pytest.raises(ValueError,match='Shared-course features'):
        load_updated(tmp_path,'training',original,tmp_path)
    bad=updated.copy();bad.loc['first','decision']='rejected'
    save(bad)
    with pytest.raises(ValueError,match='labels'):
        load_updated(tmp_path,'training',original,tmp_path)

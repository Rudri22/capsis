from dataclasses import dataclass
import json
import hashlib

import numpy as np
import pandas as pd
import pytest

from updated_inputs import recalculate
from training_sources import reconcile_schedule_matches
from validate_updated_inputs import load_updated


@dataclass
class Rule:
    rule: str
    status: str
    violated: bool = False


def example():
    table=pd.DataFrame({'n_clash_free_options':[9.], 'asked_n_clash_free_alternatives':[8.],
        'asked_clash_minutes':[30.], 'decision':['requested section'],'student':['S']},index=['r'])
    options=pd.DataFrame({'request_id':['r','r'],'option_id':['a','b']})
    return table,options


def test_unknown_warning_never_becomes_clash_free_or_zero():
    table,options=example()
    rules={('r','a'):[Rule('R5','WARN')],('r','b'):[Rule('R5','PASS')]}
    got=recalculate(table,options,rules,{'r':['a']})
    assert pd.isna(got.at['r','n_clash_free_options'])
    assert pd.isna(got.at['r','asked_clash_minutes'])
    assert got.at['r','asked_n_clash_free_alternatives']==1
    assert got.student.equals(table.student) and got.decision.equals(table.decision)


def test_known_clash_stays_advisory_and_never_fabricates_duration():
    table,options=example()
    table.at['r','asked_clash_minutes']=np.nan
    rules={('r','a'):[Rule('R5','WARN',True)],('r','b'):[Rule('R5','PASS')]}
    got=recalculate(table,options,rules,{'r':['a']})
    assert got.at['r','n_clash_free_options']==1
    assert got.at['r','asked_n_clash_free_alternatives']==1
    assert pd.isna(got.at['r','asked_clash_minutes'])
    assert rules[('r','a')][0].status=='WARN'


def test_hard_failed_section_is_excluded_but_other_rule_warnings_are_disclosed():
    table,options=example()
    rules={('r','a'):[Rule('R1','FAIL'),Rule('R5','PASS')],
           ('r','b'):[Rule('R3','SKIP'),Rule('R4','WARN'),Rule('R5','PASS')]}
    got=recalculate(table,options,rules,{'r':['a']})
    assert got.at['r','n_clash_free_options']==1
    assert rules[('r','b')][1].status=='WARN'


def test_no_requested_section_is_not_filled_from_department_placement():
    table,options=example()
    table['recorded_placed_crn']='b'
    rules={(row.request_id,row.option_id):[Rule('R5','PASS')] for row in options.itertuples()}
    got=recalculate(table,options,rules,{})
    assert pd.isna(got.at['r','asked_n_clash_free_alternatives'])
    assert pd.isna(got.at['r','asked_clash_minutes'])
    changed=table.copy();changed['decision']='rejected';changed['recorded_placed_crn']='a'
    other=recalculate(changed,options,rules,{})
    assert got[['n_clash_free_options','asked_clash_minutes']].equals(other[['n_clash_free_options','asked_clash_minutes']])


def test_missing_duplicate_or_unchecked_candidate_is_rejected():
    table,options=example()
    with pytest.raises(ValueError,match='Every candidate'):
        recalculate(table,options,{}, {})
    with pytest.raises(ValueError,match='Duplicate'):
        recalculate(table,pd.concat([options,options]),{}, {})


def test_schedule_matching_requires_nonempty_exact_unique_signature():
    target=pd.DataFrame({'request_id':['r1','r2'],'student':['p1','p2'],'course':['C','C']})
    source=pd.DataFrame({'student':['raw1','raw2'],'course':['C','C']})
    mapping={}
    reconcile_schedule_matches(target,source,{'p1':frozenset(),'p2':frozenset({'x'})},
        {'raw1':frozenset(),'raw2':frozenset({'x','y'})},mapping)
    assert mapping=={}  # neither an empty nor a subset-only match establishes identity
    reconcile_schedule_matches(target,source,{'p1':frozenset(),'p2':frozenset({'x'})},
        {'raw1':frozenset(),'raw2':frozenset({'x'})},mapping)
    assert mapping=={'raw2':'p2'}


def test_competing_targets_with_same_signature_are_not_assigned():
    target=pd.DataFrame({'request_id':['r1','r2'],'student':['p1','p2'],'course':['C','C']})
    source=pd.DataFrame({'student':['raw'],'course':['C']})
    mapping={}
    reconcile_schedule_matches(target,source,{'p1':frozenset({'x'}),'p2':frozenset({'x'})},
        {'raw':frozenset({'x'})},mapping)
    assert mapping=={}


def test_updated_labels_cannot_change_even_with_matching_file_hash(tmp_path):
    original,_=example()
    altered=original.copy();altered.at['r','decision']='rejected'
    path=tmp_path/'training_updated.pkl';altered.to_pickle(path)
    manifest={'inputs':{},'outputs':{path.name:hashlib.sha256(path.read_bytes()).hexdigest()}}
    (tmp_path/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match='labels'):
        load_updated(tmp_path,'training',original,tmp_path)


def test_training_hash_accepts_only_line_ending_equivalence():
    from train_from_organized import EXPECTED_SHA256,TRAINING
    raw=TRAINING.read_bytes().replace(b'\r\n',b'\n')
    assert hashlib.sha256(raw).hexdigest()==EXPECTED_SHA256
    assert hashlib.sha256(raw.replace(b'\n',b'\r\n').replace(b'\r\n',b'\n')).hexdigest()==EXPECTED_SHA256
    assert hashlib.sha256(raw+b' ').hexdigest()!=EXPECTED_SHA256


def test_explicit_all_sections_and_multiple_crns_remain_preferences():
    from prepare_updated_inputs import requested_choices
    requests=pd.DataFrame({'request_id':['any','two','unknown'],
        'requested_crn':['','',''],'requested_crn_raw':['all sections','11452/11453','']})
    options=pd.DataFrame([{'request_id':rid,'option_id':crn,'days':'M'}
        for rid in requests.request_id for crn in ('11452','11453','11454')])
    choices=requested_choices(requests,options)
    assert choices['any']==['11452','11453','11454']
    assert choices['two']==['11452','11453']
    assert 'unknown' not in choices

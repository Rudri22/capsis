from joint_stage import Resource, propose


def test_tree_alternative_with_only_one_listed_section_can_use_requested_section():
    row=dict(request('a',prediction='another section'),is_lab=False)
    options=[dict(option('a'),crn='100',section_resource='section:100',room_resources=['room:100'])]
    resources={'section:100':Resource(remaining=1,occupied=5,capacity=10,balance_group='course'),
               'room:100':Resource(remaining=1)}
    out=propose(202710,[row],options,resources,resource_term_code=202710)
    assert out['proposals'][0]['crn']=='100'
    assert out['tree_category_departures'][0]['reason']=='Requested section is the only listed section'


def test_balancing_fallback_frees_a_seat_for_a_competing_lab_request():
    rows=[dict(request(x),is_lab=True,submitted_at=f'2026-04-29 09:0{i}:00') for i,x in enumerate(['a','b'])]
    options=[]
    for rid in ('a','b'):
        options.extend([dict(option(rid),crn='100',section_resource='section:100',room_resources=['room:100']),
                        dict(option(rid),crn='101',section_resource='section:101',room_resources=['room:101'])])
    resources={'section:100':Resource(remaining=1,occupied=9,capacity=10,balance_group='lab'),
               'section:101':Resource(remaining=1,occupied=5,capacity=10,balance_group='lab'),
               'room:100':Resource(remaining=1),'room:101':Resource(remaining=1)}
    out=propose(202710,rows,options,resources,resource_term_code=202710)
    assert len(out['proposals'])==2
    assert {o['crn'] for o in out['proposals']}=={'100','101'}
    assert len(out['tree_category_departures'])==1


def test_fallback_does_not_move_extra_students_when_one_change_is_enough():
    rows=[dict(request(x),is_lab=True,submitted_at=f'2026-04-29 09:0{i}:00') for i,x in enumerate(['a','b','c'])]
    rows[2]['requested_crn']='102'
    options=[]
    for rid in ('a','b'):
        options.extend([dict(option(rid),crn='100',section_resource='section:100',room_resources=['room:100']),
                        dict(option(rid),crn='101',section_resource='section:101',room_resources=['room:101'])])
    options.extend([dict(option('c'),crn='102',section_resource='section:102',room_resources=['room:102']),
                    dict(option('c'),crn='101',section_resource='section:101',room_resources=['room:101'])])
    resources={'section:100':Resource(remaining=1),'section:101':Resource(remaining=2),'section:102':Resource(remaining=1),
               'room:100':Resource(remaining=1),'room:101':Resource(remaining=2),'room:102':Resource(remaining=1)}
    out=propose(202710,rows,options,resources,resource_term_code=202710)
    assert len(out['proposals'])==3
    assert len(out['tree_category_departures'])==1
    assert next(o for o in out['proposals'] if o['request_id']=='c')['crn']=='102'


def test_equal_lab_occupancy_prefers_the_requested_section():
    row=dict(request('a',prediction='another section'),is_lab=True)
    options=[dict(option('a'),crn='100',section_resource='section:100',room_resources=['room:100']),
             dict(option('a'),crn='101',section_resource='section:101',room_resources=['room:101'])]
    resources={'section:100':Resource(remaining=1,occupied=5,capacity=10,balance_group='lab'),
               'section:101':Resource(remaining=1,occupied=5,capacity=10,balance_group='lab'),
               'room:100':Resource(remaining=1),'room:101':Resource(remaining=1)}
    out=propose(202710,[row],options,resources,resource_term_code=202710)
    assert out['proposals'][0]['crn']=='100'
    assert out['tree_category_departures'][0]['request_id']=='a'


def test_no_unnecessary_alternative_when_requested_section_is_available():
    row=dict(request('a'),is_lab=True)
    options=[dict(option('a'),crn='100',section_resource='section:100',room_resources=['room:100']),
             dict(option('a'),crn='101',section_resource='section:101',room_resources=['room:101'])]
    resources={'section:100':Resource(remaining=1,occupied=9,capacity=10,balance_group='lab'),
               'section:101':Resource(remaining=1,occupied=1,capacity=10,balance_group='lab'),
               'room:100':Resource(remaining=1),'room:101':Resource(remaining=1)}
    out=propose(202710,[row],options,resources,resource_term_code=202710)
    assert out['proposals'][0]['crn']=='100'


def test_missing_requested_section_is_not_treated_as_any_section():
    r=dict(request('a',prediction='another section'),requested_crn='')
    result=propose(202710,[r],[option('a')],{'sec':Resource(remaining=1),'room':Resource(remaining=1)},
                   resource_term_code=202710)
    assert not result['proposals']
    assert 'unknown' in result['staff_review']['a'].lower()


def test_explicit_manual_choice_can_select_alternative_without_changing_tree():
    r=dict(request('a'),submitted_at='2026-04-29 09:00:00')
    alternative=dict(option('a'),crn='101')
    out=propose(202710,[r],[alternative],{'sec':Resource(remaining=1),'room':Resource(remaining=1)},
                resource_term_code=202710,manual_choices={'a':'101'})
    assert out['proposals'][0]['crn']=='101'
    assert r['prediction']=='requested section'


def test_infeasible_manual_choice_is_not_silently_accepted():
    import pytest
    with pytest.raises(ValueError,match='cannot be placed'):
        propose(202710,[request('a')],[option('a')],{'sec':Resource(remaining=1),'room':Resource(remaining=0)},
                resource_term_code=202710,manual_choices={'a':'100'})


def test_approved_exact_section_expansion_is_limited_by_room():
    resources={'section:100':Resource(remaining=0,balance_group='EECE 123',occupied=20,capacity=20),
               'room':Resource(remaining=1)}
    a=dict(request('a'),submitted_at='2026-04-29 09:00:00')
    b=dict(request('b'),submitted_at='2026-04-29 09:10:00')
    opts=[dict(option(x),section_resource='section:100') for x in ('a','b')]
    result=propose(202710,[a,b],opts,resources,resource_term_code=202710,
                   approved_section_expansions={'section:100':2})
    assert [x['request_id'] for x in result['proposals']]==['a']
    assert 'b' in result['staff_review']


def test_approved_expansion_counts_already_occupied_extra():
    resources={'section:100':Resource(remaining=0,balance_group='EECE 123',occupied=21,capacity=20),
               'room':Resource(remaining=2)}
    a=dict(request('a'),submitted_at='2026-04-29 09:00:00')
    b=dict(request('b'),submitted_at='2026-04-29 09:10:00')
    opts=[dict(option(x),section_resource='section:100') for x in ('a','b')]
    result=propose(202710,[a,b],opts,resources,resource_term_code=202710,
                   approved_section_expansions={'section:100':2})
    assert [x['request_id'] for x in result['proposals']]==['a']


def request(rid, prediction="requested section", level="E4", elective=False):
    return {"request_id": rid, "term_code": 202710, "semester_type": "spring",
            "class_level": level, "technical_elective": elective,
            "requested_crn": "100", "prediction": prediction}


def option(rid, clash=False):
    return {"request_id": rid, "term_code": 202710, "crn": "100", "hard_failure": False,
            "section_resource": "sec", "room_resources": ["room"], "clash": clash}


def test_clash_is_advisory_but_lowers_priority():
    resources = {"sec": Resource(remaining=1), "room": Resource(remaining=1)}
    result = propose(202710, [request("a"), request("b")],
                     [option("a", True), option("b", False)], resources, resource_term_code=202710)
    assert [o["request_id"] for o in result["proposals"]] == ["b"]


def test_missing_submission_times_in_equal_priority_are_flagged():
    resources = {"sec": Resource(remaining=1), "room": Resource(remaining=1)}
    result = propose(202710, [request("a", elective=True), request("b")],
                     [option("a"), option("b")], resources, resource_term_code=202710)
    assert not result["proposals"]
    assert len(result["pending_tie_proposals"]) == 1
    assert result["rerun_after_tie_decision"]
    assert result["priority_ties"][0]["request_ids"] == ["a", "b"]


def test_earlier_submission_wins_equal_priority_and_later_remains_reviewed():
    resources={'sec':Resource(remaining=1),'room':Resource(remaining=1)}
    first=dict(request('a'),submitted_at='2026-04-29 09:00:00')
    second=dict(request('b'),submitted_at='2026-04-29 09:10:00')
    result=propose(202710,[second,first],[option('b'),option('a')],resources,resource_term_code=202710)
    assert [o['request_id'] for o in result['proposals']]==['a']
    assert 'b' in result['staff_review'] and not result['priority_ties']


def test_earliest_equal_priority_wins_when_joint_allocations_tie():
    resources={x:Resource(remaining=1) for x in ['sa','sb','sc','sd','ab','ac','db','dc']}
    requests=[dict(request(x),submitted_at=f'2026-04-29 09:{i:02}:00')
              for i,x in enumerate(['a','b','c','d'])]
    mappings={'a':('sa',['ab','ac']),'b':('sb',['ab','db']),
              'c':('sc',['ac','dc']),'d':('sd',['db','dc'])}
    options=[dict(option(x),section_resource=mappings[x][0],room_resources=mappings[x][1])
             for x in ['b','c','a','d']]
    result=propose(202710,requests,options,resources,resource_term_code=202710)
    assert {o['request_id'] for o in result['proposals']}=={'a','d'}


def test_explicit_any_section_accepts_available_course_option():
    r=dict(request('a'),requested_crn='',any_section=True,submitted_at='2026-04-29 09:00:00')
    result=propose(202710,[r],[option('a')],{'sec':Resource(remaining=1),'room':Resource(remaining=1)},resource_term_code=202710)
    assert [o['crn'] for o in result['proposals']]==['100']


def test_multiple_requested_sections_accept_any_listed_choice():
    r=dict(request('a'),requested_crn='',requested_crns=['100','101'],submitted_at='2026-04-29 09:00:00')
    result=propose(202710,[r],[option('a')],{'sec':Resource(remaining=1),'room':Resource(remaining=1)},resource_term_code=202710)
    assert [o['crn'] for o in result['proposals']]==['100']


def test_any_section_remains_acceptable_if_tree_predicts_alternative():
    r=dict(request('a',prediction='another section'),requested_crn='',any_section=True)
    result=propose(202710,[r],[option('a')],{'sec':Resource(remaining=1),'room':Resource(remaining=1)},resource_term_code=202710)
    assert [o['crn'] for o in result['proposals']]==['100']


def test_graduating_e4_competition_prompts_consideration_of_capacity():
    a=dict(request('a'),graduating_this_term=True,submitted_at='2026-04-29 09:00:00')
    b=dict(request('b'),graduating_this_term=True,submitted_at='2026-04-29 09:10:00')
    result=propose(202710,[a,b],[option('a'),option('b')],{'sec':Resource(remaining=1),'room':Resource(remaining=1)},resource_term_code=202710)
    assert any(t['request_ids']==['a','b'] for t in result['graduating_e4_competitions'])


def test_requested_section_in_timetable_requires_status_review():
    r=dict(request('a'),already_registered_crn='100')
    result=propose(202710,[r],[option('a')],{'sec':Resource(remaining=0),'room':Resource(remaining=0)},resource_term_code=202710)
    assert result['requested_section_in_timetable']=={'a':'100'}
    assert not result['proposals'] and 'a' in result['staff_review']


def test_infeasible_alternative_does_not_hide_e4_priority_for_sole_feasible_seat():
    rows = [dict(request('e4', prediction='another section'), semester_type='fall',
                 submitted_at='2026-04-29 09:10:00'),
            dict(request('e1', level='E1'), semester_type='fall',
                 submitted_at='2026-04-29 09:00:00')]
    options = [option('e4'), dict(option('e4'), crn='101', hard_failure=True), option('e1')]
    result = propose(202710, rows, options,
                     {'sec': Resource(remaining=1), 'room': Resource(remaining=1)},
                     resource_term_code=202710)
    assert [o['request_id'] for o in result['proposals']] == ['e4']
    assert 'e1' in result['staff_review']
    assert result['tree_category_departures'][0]['reason'] == 'Requested section is the only feasible section'


def test_alternative_prediction_still_checks_already_held_requested_section():
    row = dict(request('a', prediction='another section'), already_registered_crn='100')
    options = [option('a'), dict(option('a'), crn='101')]
    result = propose(202710, [row], options,
                     {'sec': Resource(remaining=2), 'room': Resource(remaining=2)},
                     resource_term_code=202710)
    assert result['requested_section_in_timetable'] == {'a': '100'}
    assert not result['proposals']
    assert 'verify timing' in result['staff_review']['a']


def test_full_alternative_is_not_counted_as_a_feasible_escape_from_priority():
    rows=[dict(request('e4',prediction='another section'),semester_type='fall',submitted_at='2026-04-29 09:10:00'),
          dict(request('e1',level='E1'),semester_type='fall',submitted_at='2026-04-29 09:00:00')]
    options=[option('e4'),dict(option('e4'),crn='101',section_resource='full',room_resources=['full-room']),option('e1')]
    resources={'sec':Resource(remaining=1),'room':Resource(remaining=1),
               'full':Resource(remaining=0),'full-room':Resource(remaining=1)}
    result=propose(202710,rows,options,resources,resource_term_code=202710)
    assert [o['request_id'] for o in result['proposals']]==['e4']


def test_alternative_with_missing_resource_evidence_does_not_hide_priority():
    rows=[dict(request('e4',prediction='another section'),semester_type='fall',submitted_at='2026-04-29 09:10:00'),
          dict(request('e1',level='E1'),semester_type='fall',submitted_at='2026-04-29 09:00:00')]
    options=[option('e4'),dict(option('e4'),crn='101',resource_evidence_missing='room evidence unknown'),option('e1')]
    result=propose(202710,rows,options,{'sec':Resource(remaining=1),'room':Resource(remaining=1)},resource_term_code=202710)
    assert [o['request_id'] for o in result['proposals']]==['e4']


def test_new_and_rejected_decisions_are_not_allocated():
    result = propose(202710, [request("a", "new section"), request("b", "rejected")], [], {}, resource_term_code=202710)
    assert not result["proposals"]
    assert "staff" in result["staff_review"]["a"].lower()
    assert "staff" in result["staff_review"]["b"].lower()


def test_inventory_from_other_semester_is_rejected():
    import pytest
    with pytest.raises(ValueError, match="inventory"):
        propose(202710, [request("a")], [option("a")],
                {"sec": Resource(remaining=1), "room": Resource(remaining=1)}, resource_term_code=202620)


def test_joint_expansion_is_provisional_and_respects_room():
    resources={'section:100':Resource(remaining=0,balance_group='EECE 123',occupied=20,capacity=20),
               'room':Resource(remaining=1)}
    rows=[dict(option(rid),section_resource='section:100') for rid in ('a','b')]
    result=propose(202710,[request('a'),request('b')],rows,resources,resource_term_code=202710,
                   historical_course_limits={'EECE 123':2})
    assert not result['proposals']
    scenario=result['historical_expansion_scenario']
    assert scenario['staff_approval_required']
    assert len(scenario['proposals'])==1
    assert scenario['additional_seats_by_section']['section:100']==1


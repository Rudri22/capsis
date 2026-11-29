import pytest

from priority_context import priority_context, priority_score


def test_spring_e4_is_priority_and_semester_remains_allocator_context():
    e4 = priority_context(semester_type="spring", class_level="E4",
                          technical_elective=True, clash=True)
    assert e4["spring_e4_priority"] == 1
    assert e4["technical_elective"] is True
    e3 = priority_context(semester_type="spring", class_level="E3",
                          technical_elective=None, clash=False)
    assert e3["spring_e4_priority"] == 0
    assert priority_score(e4, 10) > priority_score(e3, 10)


def test_elective_does_not_break_a_spring_e4_tie():
    elective = priority_context(semester_type="spring", class_level="E4", technical_elective=True, clash=False)
    other = priority_context(semester_type="spring", class_level="E4", technical_elective=False, clash=False)
    assert priority_score(elective, 2) == priority_score(other, 2)


def test_unknown_priority_facts_are_not_assumed():
    context = priority_context(semester_type="spring", class_level=None,
                               technical_elective=None, clash=None)
    assert context["spring_e4_priority"] is None
    assert priority_score(context, 2) is None
    with pytest.raises(ValueError):
        priority_context(semester_type="spring", class_level="E4",
                         technical_elective="yes", clash=False)


def test_unknown_fall_class_does_not_invent_an_e4_priority():
    context=priority_context(semester_type='fall',class_level=None,technical_elective=None,clash=False)
    assert context['spring_e4'] is False
    assert priority_score(context,10)==1


def test_fall_e4_has_priority_over_fall_e3_without_assuming_graduation():
    e4=priority_context(semester_type='fall',class_level='E4',technical_elective=None,clash=True)
    e3=priority_context(semester_type='fall',class_level='E3',technical_elective=None,clash=False)
    assert priority_score(e4,10)>priority_score(e3,10)


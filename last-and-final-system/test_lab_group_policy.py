from lab_group_policy import is_confirmed_group_lab, load_confirmed_groups


def test_group_lab_confirmation_is_scoped_to_term_course_and_lab_meeting():
    records=load_confirmed_groups()
    assert is_confirmed_group_lab('202710','EECE 425','Lab',records)
    assert not is_confirmed_group_lab('202620','EECE 425','Lab',records)
    assert not is_confirmed_group_lab('202710','EECE 425','Lecture',records)
    assert not is_confirmed_group_lab('202710','EECE 330','Lab',records)


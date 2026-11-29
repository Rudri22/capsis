import pandas as pd
from request_class_evidence import resolve_class_level


def test_staff_entered_request_uses_same_students_same_term_form_only():
    data=pd.DataFrame([{'term_code':'202710','student':'S1','staff_added':'True','class_code':''},
                       {'term_code':'202710','student':'S1','staff_added':'False','class_code':'E4'},
                       {'term_code':'202620','student':'S1','staff_added':'False','class_code':'E3'},
                       {'term_code':'202710','student':'S2','staff_added':'False','class_code':'E2'}])
    assert resolve_class_level(data.iloc[0],data)==('E4','same_student_same_term_form')


def test_conflicting_or_unmapped_levels_stay_unknown():
    data=pd.DataFrame([{'term_code':'202710','student':'S1','staff_added':'True','class_code':''},
                       {'term_code':'202710','student':'S1','staff_added':'False','class_code':'E3'},
                       {'term_code':'202710','student':'S1','staff_added':'False','class_code':'E4'}])
    assert resolve_class_level(data.iloc[0],data)==(None,'unknown')
    data.loc[0,'class_code']='JUNIOR'
    assert resolve_class_level(data.iloc[0],data)==(None,'unknown')


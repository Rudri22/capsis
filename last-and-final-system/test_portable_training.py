import numpy as np
import pandas as pd

from decision_tree_model import Encoder, recommend
from train_from_organized import grouped_folds


def test_encoder_preserves_missing_and_distinguishes_unknown_from_rare():
    frame=pd.DataFrame({'major':['ECE']*10+['rare',None], 'number':[1.0]*11+[np.nan]})
    encoded=Encoder().fit(frame,['major','number']).transform(frame)
    assert encoded.loc[10,'major=other']==1
    assert encoded.loc[11,'major=unknown']==1
    assert np.isnan(encoded.loc[11,'number'])


def test_new_section_threshold_keeps_high_confidence_recommendations():
    class Model:
        classes_=np.array(['new section','requested section'])
        def predict_proba(self, _):
            return np.array([[0.69,0.31],[0.70,0.30]])
    assert recommend(Model(),pd.DataFrame({'x':[1,2]})).tolist()==['requested section','new section']


def test_validation_never_splits_a_students_requests():
    frame=pd.DataFrame({'student':[f'S{i}' for i in range(10) for _ in range(2)],
                        'decision':['requested section','another section']*10},
                       index=[f'R{i}' for i in range(20)])
    for train,valid in grouped_folds(frame):
        assert not set(frame.iloc[train].student) & set(frame.iloc[valid].student)


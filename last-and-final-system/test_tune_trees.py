import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import accuracy_score,balanced_accuracy_score,f1_score

from decision_tree_model import recommend
from tune_trees import metrics,class_weight,probability_decisions,select,validate_folds,training_gate,LABELS


def test_metrics_match_independent_sklearn_definitions_and_count_erroneous_rejections():
    actual=np.array(LABELS*3,dtype=object)
    predicted=actual.copy();predicted[0]='rejected';predicted[1]='requested section';predicted[2]='another section'
    result=metrics(actual,predicted)
    assert result['accuracy']==accuracy_score(actual,predicted)
    assert result['balanced_accuracy']==pytest.approx(balanced_accuracy_score(actual,predicted))
    assert result['macro_f1']==pytest.approx(f1_score(actual,predicted,labels=list(LABELS),average='macro'))
    assert result['erroneous_rejections']==1


def test_moderate_weights_use_only_the_passed_training_fold():
    weights=class_weight('moderate',['a']*9+['b'])
    assert weights['b']/weights['a']==pytest.approx(3)
    assert class_weight('moderate',['a','b'])=={'a':1.,'b':1.}


def test_probability_cache_keeps_exact_existing_new_section_semantics():
    class Model:
        classes_=np.array(['another section','new section','requested section'])
        def predict_proba(self,x):return np.array([[.2,.6,.2],[.1,.7,.2]])
    model=Model();x=pd.DataFrame({'x':[1,2]})
    for threshold in (.5,.7):
        assert probability_decisions(model,model.predict_proba(x),threshold).tolist()==recommend(model,x,threshold=threshold).tolist()


def record(depth,accuracy,macro,rejections,weight='none',leaf=5,threshold=.7):
    return {'parameters':dict(depth=depth,leaf=leaf,weight=weight,threshold=threshold),
        'metrics':dict(accuracy=accuracy,macro_f1=macro,erroneous_rejections=rejections)}


def test_selection_blocks_illusory_class_improvement_from_more_errors_or_false_rejections():
    results=[record(2,.7,.4,3),record(4,.72,.42,2),record(6,.68,.8,1,weight='moderate'),record(5,.75,.75,4,weight='balanced'),record(5,.73,.5,2,weight='moderate')]
    baseline,candidate,_=select(results)
    assert baseline==1 and candidate==4


def test_student_leakage_and_incomplete_predictions_are_rejected():
    table=pd.DataFrame({'student':['a','a','b','c']})
    with pytest.raises(ValueError,match='student'):
        validate_folds(table,[(np.array([0,2]),np.array([1,3]))])
    with pytest.raises(ValueError,match='one held-out'):
        validate_folds(table,[(np.array([0,1]),np.array([2,3]))])


def test_no_improvement_does_not_pass_the_training_gate():
    baseline=dict(macro_f1=.4,accuracy=.7,erroneous_rejections=3)
    assert not all(training_gate(baseline,baseline).values())
    assert all(training_gate(baseline,dict(macro_f1=.5,accuracy=.71,erroneous_rejections=2)).values())


def test_encoder_never_fits_validation_rows_during_search(monkeypatch):
    import tune_trees
    from decision_tree_model import Encoder
    seen=[]
    class SpyEncoder(Encoder):
        def fit(self,table,columns):
            seen.append(set(table.index))
            return super().fit(table,columns)
    monkeypatch.setattr(tune_trees,'Encoder',SpyEncoder)
    table=pd.DataFrame({'student':[str(i) for i in range(20)],'decision':list(LABELS)*5,'x':range(20)})
    folds=[(np.arange(10),np.arange(10,20)),(np.arange(10,20),np.arange(10))]
    grid=[dict(depth=2,leaf=3,weight='none',threshold=.7),dict(depth=2,leaf=3,weight='none',threshold=.5)]
    tune_trees.candidate_search(table,['x'],folds,grid)
    assert seen==[set(range(10)),set(range(10,20))]


def test_temporal_split_purges_students_and_never_reaches_future_term():
    from tune_temporal_trees import temporal_splits
    table=pd.DataFrame({'term_code':[202520,202520,202610,202610,202620],
        'student':['a','b','a','c','b']})
    splits=temporal_splits(table)
    assert list(splits[0][1].index)==[1]
    assert list(splits[1][1].index)==[0,2,3]
    for term,train,valid,_ in splits:
        assert train.term_code.max()<term
        assert not set(train.student)&set(valid.student)

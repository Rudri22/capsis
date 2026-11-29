"""Train both approved trees with unknown timetables left unknown."""
import hashlib,json,sys
from pathlib import Path
import joblib
import pandas as pd

root=Path(__file__).resolve().parent.parent; work=root/'work'; private=work/'fall_private'
raise RuntimeError('Fall timetable was updated: rebuild test features from the current organized timetable before training/evaluation.')
sys.path[:0]=[str(private/'pinned/model'),str(private/'pinned/pipeline')]
from capsis_model import trees

src=private/'sources';frame,dec=trees.load_frame(str(src/'clean'),str(src/'resis'),str(src/'request_time'),department=True)
train=trees.request_table(frame,dec)
test=pd.read_pickle(private/'last_final/fall_tree_inputs_new_timetable.pkl').drop(index='202710-0185')
release=json.loads((work/'capsis_allocator/model/released/selected_tree.json').read_text())
full=release['input_columns'];used={x['feature'].split('=',1)[0] for x in release['nodes'] if 'feature' in x};small=[x for x in full if x in used]
assert len(train)==930 and len(test)==188 and len(full)==34 and len(small)==11
assert set(train.term_code)=={202520,202610,202620} and set(test.term_code)=={202710}
out={'training_requests':930,'test_requests':188,'excluded_request':'202710-0185','training_terms':[202520,202610,202620], 'assumptions':'Unknown E1 timetables remain unknown; prerequisites off. Test previously inspected. Retrospective features include reconstructed information.','models':{}}
for name,columns in [('34',full),('11',small)]:
 print('Training',name,'input model',flush=True)
 depth=trees.pick_depth(train,columns,[2,3,4,5],5,'none',0,'student')
 predictions,model=trees.fit_predict(train,test,columns,depth,5,'none',0,True)
 path=private/f'last_final/tree_{name}_inputs_final.joblib'
 joblib.dump({'encoder':model['encoder'],'tree':model['tree'],'inputs':columns,'new_section_threshold':trees.NEW_SECTION_BAR},path)
 pred=pd.Series(predictions['tree'],index=test.index)
 out['models'][name]={'depth':depth,'correct':int(pred.eq(test.decision).sum()),'predictions':pred.value_counts().to_dict(),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
 pred.rename('prediction').to_csv(private/f'last_final/fall_{name}_final_predictions.csv')
 print(out['models'][name],flush=True)
(private/'last_final/final_tree_training.json').write_text(json.dumps(out,indent=2),encoding='utf8')

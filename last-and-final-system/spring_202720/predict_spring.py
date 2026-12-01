import sys, os, warnings, joblib
from pathlib import Path
warnings.filterwarnings('ignore')
import pandas as pd, numpy as np
HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('CAPSIS_ROOT', HERE.parents[1]))   # repo checkout
sys.path[:0] = [str(ROOT/'last-and-final-system'), str(ROOT/'model')]
from decision_tree_model import recommend
import explain_decisions as ed
from sklearn.tree import _tree

BUILD = Path(os.environ.get('CAPSIS_SPRING_BUILD', HERE/'build'))
art = joblib.load(HERE/'model/tree_selected_inputs_final.joblib')
tree, enc, inputs = art['tree'], art['encoder'], art['inputs']

base = pd.read_csv(BUILD/'features/spring_request_table.csv', dtype={'request_id':str}).set_index('request_id')
comp = pd.read_csv(BUILD/'features/spring_competition.csv', dtype={'request_id':str}).set_index('request_id')
feat = base.join(comp)
X = enc.transform(feat[inputs])
pred = recommend(tree, X)

# plain-English reasons from the decision path (reuse explain_decisions phrasing)
names = list(X.columns)
def why(i):
    return "The model saw that:\n" + "\n".join(f"• {c}" for c in ed._clauses(tree, X.iloc[i], names))

req = pd.read_csv(BUILD/'clean/requests.csv', dtype=str).set_index('request_id')
ELABEL={1.0:'E1',2.0:'E2',3.0:'E3',4.0:'E4',5.0:'GR',6.0:'PhD'}
rows=[]
for i,rid in enumerate(feat.index):
    rc = str(req.loc[rid,'requested_crn']) if rid in req.index else ''
    rc = '(any section)' if rc.strip() in ('','nan','None') else rc
    cl = feat.loc[rid,'class_level']
    rows.append({'Request ID':rid,'Course':feat.loc[rid,'course'],
        'Student year': ELABEL.get(cl,'') if pd.notna(cl) else '',
        'Requested CRN': rc, 'Model recommendation': pred[i],
        'Why the model decided this': why(i)})
out = pd.DataFrame(rows)
out.to_csv(BUILD/'features/spring_predictions.csv', index=False)
print('predictions for', len(out), 'requests')
print('distribution:', out['Model recommendation'].value_counts().to_dict())

"""Earlier-to-later training-term checks; no Fall 202710 data or labels loaded."""

import _paths  # Resolve the independent system without moving its files.
import argparse
import json
from pathlib import Path
import pandas as pd
from tune_trees import candidate_search,select,fit_artifact,metrics,LABELS
from train_from_organized import TRAINING,RELEASE,ROOT,grouped_folds
from decision_tree_model import recommend


def audit(output,updated_inputs):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    original=pd.read_csv(TRAINING,dtype={'request_id':str,'student':str}).set_index('request_id')
    from validate_updated_inputs import load_updated
    updated=load_updated(Path(updated_inputs),'training',original,ROOT)
    release=json.loads(RELEASE.read_text());full=release['input_columns']
    used={n['feature'].split('=',1)[0] for n in release['nodes'] if 'feature' in n}
    small=[c for c in full if c in used]
    result={'purpose':'Chronological robustness check within the three training terms; no final-model changes or Fall-based selection.',
        'note':'Students in the later term are purged from the earlier training subset. Source features remain historical reconstructions; this is not a prospective trial.',
        'evaluations':{}}
    for version,table in [('original',original),('updated',updated)]:
        for n,columns in [('34',full),('11',small)]:
            evaluations=[]
            for term in (202610,202620):
                valid=table[table.term_code.eq(term)]
                earlier=table[table.term_code.lt(term)]
                train=earlier[~earlier.student.isin(valid.student)]
                assert not set(train.student)&set(valid.student)
                search,_=candidate_search(train,columns,grouped_folds(train))
                b,c,_=select(search)
                record={'validation_term':term,'training_requests_after_student_purge':len(train),
                    'validation_requests':len(valid),'removed_overlapping_training_requests':len(earlier)-len(train)}
                for label,index in [('baseline',b),('candidate',c)]:
                    fit=fit_artifact(train,columns,search[index]['parameters'])
                    pred=recommend(fit['tree'],fit['encoder'].transform(valid),threshold=fit['new_section_threshold'])
                    record[label]={'parameters':search[index]['parameters'],'metrics':metrics(valid.decision,pred)}
                evaluations.append(record)
                print(f'Checked {version}-{n}: earlier data -> {term}',flush=True)
            result['evaluations'][f'{version}-{n}']=evaluations
    (output/'temporal_validation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--updated-inputs',type=Path,required=True)
    a=p.parse_args();audit(a.output,a.updated_inputs)

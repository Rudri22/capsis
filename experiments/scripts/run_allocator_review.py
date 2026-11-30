"""Reproduce the department-review rerun with frozen locally saved models."""
import _paths
import argparse
import hashlib
import json
from pathlib import Path

from run_fall_replay_from_branch import invoke

ROOT=_paths.ROOT


def run(original,updated,baseline,output):
    original,updated,baseline,output=(Path(p).resolve() for p in (original,updated,baseline,output))
    if not all((baseline/v/f'fall_{n}_system_results.csv').exists()
               for v in ('original','updated') for n in ('34','11')):
        raise ValueError('Supply the preserved pre-fix baseline results for all four configurations')
    output.mkdir(parents=True,exist_ok=False)
    files=[p for p in (ROOT/'last_final_data').rglob('*') if p.is_file()]
    files+=list((ROOT/'last-and-final-system/pr53').rglob('*.py'))
    for version,models in [('original',original/'models'),('updated',updated/'models')]:
        files+=list(models.glob('*.joblib'))
        files+=list((baseline/version).glob('fall_*_system_results.csv'))
    names=lambda p:str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
    protocol=dict(base_commit='22f67fb34e7899616e530cd0e52e094c709cda51',
        purpose='Department-requested allocator fixes; use preserved pre-fix results, same four fitted models and same 188 requests. No retraining or model selection.',
        unchanged_sha256={names(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    (output/'protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8',newline='\n')
    invoke('run_prepared_fall.py','--run',original,'--models',original/'models',
           '--results-output',output/'original')
    invoke('run_prepared_fall.py','--run',original,'--models',updated/'models',
           '--updated-inputs',updated,'--results-output',output/'updated')
    invoke(Path(__file__).resolve().with_name('evaluate_allocator_review.py'),'--study',output,
           '--run',original,'--baseline',baseline,'--output',output/'report')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--updated-inputs',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();run(a.run,a.updated_inputs,a.baseline,a.output)

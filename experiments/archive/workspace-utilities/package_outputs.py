"""Package reviewable code and verified local reports without source student data."""
from pathlib import Path
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from html.parser import HTMLParser

BASE=Path(__file__).resolve().parent.parent
repo=BASE/'work/capsis'
out=BASE/'outputs';out.mkdir(exist_ok=True)
report=repo/'local-output/final-comparison/report'
metadata=json.loads((report/'comparison.json').read_text(encoding='utf-8'))
content=(report/'CAP-SIS-comparison.html').read_text(encoding='utf-8')
assert len(metadata['configurations'])==4
assert all(v['requests']==188 and v['optimizer_optimal'] for v in metadata['configurations'].values())
assert content.count('<tr data-diff=')==188
assert len(metadata['live_input_requirements'])==34
assert not re.search(r'\b\d{9}\b',content), 'Review report for possible raw identifier'
for name in ('CAP-SIS-comparison.html','comparison.json'):
    shutil.copyfile(report/name,out/name)
modified=subprocess.check_output(['git','diff','--name-only'],cwd=repo,text=True).splitlines()
added=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=repo,text=True).splitlines()
files=sorted(set(modified+added))
assert all(p=='.gitignore' or p.startswith('last-and-final-system/') for p in files)
assert all(Path(p).suffix in ('.py','.md','.txt') or p=='.gitignore' for p in files)
patch=[]
for name in files:
    old=subprocess.run(['git','show','HEAD:'+name],cwd=repo,capture_output=True).stdout.decode('utf-8') if name in modified else ''
    new=(repo/name).read_text(encoding='utf-8')
    patch.append('diff --git a/'+name+' b/'+name+'\n')
    patch.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),
        fromfile='a/'+name if name in modified else '/dev/null',tofile='b/'+name))
(out/'CAP-SIS-code-changes.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
with zipfile.ZipFile(out/'CAP-SIS-code-changes.zip','w',zipfile.ZIP_DEFLATED) as z:
    for name in files:z.write(repo/name,name)
    z.writestr('CHANGESET.txt','Base branch: last-and-final\nBase commit: 038644bada5de3a0e65b43ef8bfd38d9f7decb4e\nContains implementation and documentation only; no generated student-level results.\nRun: python last-and-final-system/run_input_comparison.py --output local-output/input-comparison\nPython 3.12; dependencies: last-and-final-system/requirements-reproducible.txt\n')
lines=['CAP-SIS continuation — 29 November 2026','',
    'Private GitHub access verified. last-and-final matched checkpoint 038644bada5de3a0e65b43ef8bfd38d9f7decb4e before changes.',
    'Implementation and runs are local. No commits or pushes were made. Generated runs are ignored by Git.',
    '', 'Configuration | Category matches /188 | Section proposals | Staff reviews']
for key,s in metadata['configurations'].items():
    lines.append(f'{key} | {s["tree_correct"]} | {s["proposed_sections"]} | {s["staff_review"]}')
lines+=['','Matching and decisions:',
    '22 of the initial 24 matches were resolved. 928 of 930 training requests now link to source forms.',
    '202520-0268 and 202520-0269 remain indistinguishable between two MECH source records with no timetable. No identity was guessed.',
    'All 930 approved training requests are retained. Only approved reference fields and established preferences are used for unresolved identities; unavailable form-only facts stay unknown.',
    'Only three approved clash-comparison fields are recalculated after pinned PR #53 non-allocating checks. All other input fields and labels are checked unchanged.',
    'Training timetables are partial reconstructions. The updated checker does not treat them as verified request-time clash evidence.',
    'Prerequisite checks remain off. Clashes remain advisory. Historical expansions remain staff-review scenarios.',
    'The existing branch allocator also prioritizes Fall E4 students. This inherited policy was retained equally across configurations and is flagged for policy review.',
    '', 'Verification:',
    '62 focused tests passed. Fresh four-configuration command completed. All optimizers reported optimal.',
    'Every training section count matches the approved reference; all comparisons use the same 188 ordered requests and labels.',
    'Report checked for 188 request rows and all 34 input provenance entries.',
    '', 'Use the HTML report for section proposals, reasons, clashes and balance. comparison.json contains aggregate metrics.',
    'The ZIP and patch contain code/documentation only. Apply to the checked checkpoint or review against later branch changes.',
    '', 'Limitations:', *metadata['warnings']]
(out/'CAP-SIS-continuation.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'output_files':[p.name for p in out.iterdir() if p.is_file()],
    'code_files':len(files),'report_requests':188,
    'summary':{k:{n:v[n] for n in ('tree_correct','proposed_sections','staff_review','estimated_occupancy_rate','mean_course_occupancy_spread','proposal_clash_evidence')} for k,v in metadata['configurations'].items()},
    'changes':metadata['changes'],'balance_scope':metadata['balance_scope']},indent=2))

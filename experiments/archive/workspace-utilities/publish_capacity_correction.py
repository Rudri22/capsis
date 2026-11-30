"""Publish corrected local artifacts and clearly mark older projections."""
from pathlib import Path
import difflib
import hashlib
import json
import shutil
import subprocess
import zipfile

BASE=Path(__file__).resolve().parent.parent
REPO=BASE/'work/capsis'
OUT=BASE/'outputs'
run=REPO/'local-output/capacity-corrected'
checks=[]
for version in ('original','updated'):
    report=json.loads((run/version/'fall_final_system_replay.json').read_text())
    assert report['capacity_basis']=='archived_counts_minus_selected_cohort_v1'
    for model in ('34','11'):
        audit=json.loads((run/version/f'capacity_audit_{model}.json').read_text())
        for scenario in ('main','historical_expansion_scenario'):
            check=audit[scenario]
            assert check['checked'] and check['additional_room_capacity_violations']==0
            assert all(r['proposed_additions']<=max(0,r['physical_capacity']-r['protected_background']) for r in check['rooms'])
        checks.append({'version':version,'model':model,'proposals':report['models'][model]['proposed_sections'],
            'staff_review':report['models'][model]['staff_review'],'tree_correct':report['models'][model]['tree_correct'],
            'room_resources_checked':audit['main']['room_resources_checked'],
            'additional_room_capacity_violations':0})
shutil.copyfile(run/'report/CAP-SIS-comparison.html',OUT/'CAP-SIS-capacity-corrected.html')
shutil.copyfile(run/'report/comparison.json',OUT/'CAP-SIS-capacity-corrected.json')
metadata=json.loads((run/'report/comparison.json').read_text())
old_marker='<!-- capacity-correction-superseded -->'
banner=old_marker+'<p style="background:#fff0cf;border:3px solid #a65d00;padding:20px;font:18px system-ui"><b>Earlier allocation results — superseded.</b> A capacity-population counting bug has been corrected. This page is retained as a historical diagnostic, not the current allocation result. <a href="CAP-SIS-capacity-corrected.html">Open the corrected replay report</a>. Tree-category predictions were unchanged; allocation counts and capacity projections changed.</p>'
for name in ('CAP-SIS-comparison.html','CAP-SIS-versus-department.html'):
    path=OUT/name
    source=path.read_text(encoding='utf-8')
    if old_marker not in source:
        index=source.index('</h1>')+len('</h1>')
        path.write_text(source[:index]+banner+source[index:],encoding='utf-8')
for name in ('comparison.json','CAP-SIS-department-comparison.json'):
    path=OUT/name;data=json.loads(path.read_text(encoding='utf-8'))
    data['artifact_status']='Historical diagnostic of earlier allocations; superseded by capacity-corrected replay.'
    data['replacement_report']='CAP-SIS-capacity-corrected.html'
    path.write_text(json.dumps(data,indent=2),encoding='utf-8')
for name in ('CAP-SIS-continuation.txt','CAP-SIS-department-study-notes.txt'):
    path=OUT/name;source=path.read_text(encoding='utf-8')
    if not source.startswith('SUPERSEDED'):
        path.write_text('SUPERSEDED ALLOCATION COUNTS: see CAP-SIS-capacity-correction.txt and CAP-SIS-capacity-corrected.html. The text below is retained as a historical diagnostic.\n\n'+source,encoding='utf-8')
modified=subprocess.check_output(['git','diff','--name-only'],cwd=REPO,text=True).splitlines()
added=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=REPO,text=True).splitlines()
files=sorted(set(modified+added))
assert all(p=='.gitignore' or p.startswith('last-and-final-system/') for p in files)
assert all(Path(p).suffix in ('.py','.md','.txt') or p=='.gitignore' for p in files)
patch=[]
for name in files:
    old=subprocess.run(['git','show','HEAD:'+name],cwd=REPO,capture_output=True).stdout.decode('utf-8') if name in modified else ''
    new=(REPO/name).read_text(encoding='utf-8')
    patch.append(f'diff --git a/{name} b/{name}\n')
    patch.extend(difflib.unified_diff(old.splitlines(keepends=True),new.splitlines(keepends=True),fromfile='a/'+name if name in modified else '/dev/null',tofile='b/'+name))
(OUT/'CAP-SIS-code-changes.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
with zipfile.ZipFile(OUT/'CAP-SIS-code-changes.zip','w',zipfile.ZIP_DEFLATED) as z:
    for name in files:z.write(REPO/name,name)
    z.writestr('CHANGESET.txt','Base: last-and-final at 038644bada5de3a0e65b43ef8bfd38d9f7decb4e\nIncludes capacity-population correction and tests. No generated student-level results.\nRun: python last-and-final-system/run_input_comparison.py --output local-output/new-comparison\nCapacity remains a conditional retrospective reconstruction, not a verified live inventory.\n')
text='''CAP-SIS capacity-population correction

Cause: the earlier local replay subtracted every used override holder from
archived section enrollment but added back only selected-cohort proposals.
The subtraction and addition described different student populations.

Fix: protect noncohort seats using archived enrollment minus only distinct
recorded seats for the selected 188 requests. Replacing the cohort's recorded
placements reproduces the archived totals exactly. Other courses sharing or
overlapping room times are counted. Proposed switch releases do not create
available seats before confirmation. Original negative estimates stay flagged.

This is a local retrospective accounting correction, conditional on the cohort
placements being included in the archive; snapshot timing remains unverified.
No university registration, source student record, training input or trained
model was changed. No commits or pushes were made.

Verification: 70 focused tests passed; all four saved models replayed; main
and historical-expansion plans checked against every modeled room resource.
No plan added a seat beyond the recorded remaining room capacity. Existing
archive overcapacity or data contradictions remain flagged; these checks are
not certification of live completeness or real-world safety.

Earlier allocation counts and room projections are superseded. Frozen tree
category agreement is unchanged. Corrected proposal / staff-review counts:
'''
for check in checks:text+=f'{check["version"]}-{check["model"]}: {check["proposals"]} proposals, {check["staff_review"]} reviews; tree categories matching: {check["tree_correct"]}/188.\n'
text+='\nOpen CAP-SIS-capacity-corrected.html for current replay results. The older department-comparison page is retained only as a diagnostic of the issue.\n'
(OUT/'CAP-SIS-capacity-correction.txt').write_text(text,encoding='utf-8')
(OUT/'CAP-SIS-capacity-verification.json').write_text(json.dumps({'tests_passed':70,'replays':checks,
    'capacity_basis':metadata['capacity_basis'],'reconciliation':metadata['capacity_reconciliation']},indent=2),encoding='utf-8')
print(json.dumps({'replays':checks,'code_files':len(files),'artifacts_marked_superseded':True},indent=2))

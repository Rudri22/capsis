# Website model release: PR #70

The Fall walkthrough uses the PR #70 release at commit
`6043ccc73be343a4e07f67b7217c367b66167574`.

- Fitted model SHA-256:
  `6145dfbcc06f988e9af6a37c3e5d97b539b4f4381aeba0973667b032d031b462`.
- `pr70_tree.json` is a safe JSON export of that fitted tree and encoder. Website
  inference does not load pickle/joblib or depend on the training sklearn version.
- Standing floors and historical course expansion ceilings are copied from the
  same commit. Standing is a historical proxy, not verified prerequisite evidence.
  The UI retains human review and department control.
- `pr70_vendor/` contains the unchanged joint optimizer and pinned PR #53 engine.
  `manifest.json` checks normalized source hashes before each isolated execution.
- The adapter supplies current semester sections, verified physical/shared-room
  limits, recorded preferences and timetables. Known timetable conflicts, including
  conflicts between a student's pending allocations, are hard constraints in the
  website. Missing evidence is sent for department review.
- This release can allocate requested-section routes as well as alternative
  routes. Tree category departures are saved with their optimizer explanations.
  Model suggestions never register students or open sections.

Private Fall inputs are rebuilt from this release's `prepare_inputs.py`,
`prepare_updated_inputs.py`, and `prepare_competition_inputs.py`. The resulting ten
fields per request are stored outside Git in `.local/fall-demo-pr70.json`, with
the release, artifact and feature-preparation hashes. Runtime verifies the release
and cohort before scoring. Private source inputs and student workbooks remain
outside the repository.

An existing reviewed semester must be upgraded explicitly; deployment alone does
not silently replace a paired model run. Back up the database, then run:

```powershell
python manage.py upgrade_demo_model --term 202710 --actor <department-admin>
```

The old run remains in the audit history. Existing agreements and disagreements
are retained, agreed sections consume seats during the new allocation, and actual
registration records are unchanged. The generate button remains single-use for
the semester. New demo runs use the pinned PR #70 release automatically.

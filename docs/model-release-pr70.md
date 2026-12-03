# Final website model release

Authoritative entry: [final work](../final/README.md). Current policy is
**tree-classification-preserved-v1** with **shared-physical-vacancies-v2**.
The frozen tree is unchanged. Current Fall result is **158 supported / 30 reviews**,
including 150 new suggestions and eight existing confirmations; exact CRN matching
is 101/188. See [final Fall results](../final/results/fall/results.json) and
[current baselines](../final/results/baselines/Comparison.txt).

Earlier 161/27 or category-departure measurements are superseded experiments.

The [3 December full rerun](fall-pipeline-rerun-20261203.txt) rebuilds sources,
verifies 188/188 native-to-JSON prediction parity and records the earlier
website department comparison. Use `model/requirements-selected-release.txt`
for the matching refit environment; upstream's older scikit-learn 1.6.1 pin
changes three predictions. The deployed JSON tree remains unchanged.

The Fall walkthrough uses the PR #70 release at commit
`6043ccc73be343a4e07f67b7217c367b66167574`.

A [shared-capacity retraining candidate](shared-capacity-retraining.md) has been
trained and evaluated separately. The current tree remains selected: the
candidate's small room-balance gain comes with fewer offers, more staff reviews,
and lower Fall department agreement. The shared-capacity allocator is active for
the selected tree; the student form and deployment ZIP keep the same contract.

- Fitted model SHA-256:
  `6145dfbcc06f988e9af6a37c3e5d97b539b4f4381aeba0973667b032d031b462`.
- `pr70_tree.json` is a safe JSON export of that fitted tree and encoder. Website
  inference does not load pickle/joblib or depend on the training sklearn version.
- Standing floors are copied from the same commit. Historical expansion
  ceilings are retained as release artifacts but do not limit physical vacancies. Standing is a historical proxy, not verified prerequisite evidence.
  The UI retains human review and department control.
- `pr70_vendor/` contains the pinned PR #53 engine plus the versioned allocation
  priority overlay. The manifest distinguishes the upstream revision from the
  policy revision; this is not an unchanged upstream optimizer.
  `manifest.json` checks normalized source hashes before each isolated execution.
- The adapter supplies current semester sections, verified physical/shared-room
  limits, recorded preferences and timetables. Known timetable conflicts, including
  conflicts between a student's pending allocations, are hard constraints in the
  website. Missing evidence is sent for department review.
- This release checks/reserves requested sections and assigns feasible alternatives
  without changing the tree classification. A standing concern is a separate review hold.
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

## Department explanations

The review panel separates the original tree recommendation, the allocator's
placement/review outcome, and current checks for the section being previewed.
Tree factors come only from inputs on the actual saved decision path; counts
and room facts are described at request time, not as promises about live seats.
The source artifact and prepared identity are verified before deriving factors.
New runs retain their input features and priority-tie evidence in the private
audit record, including whether submission times were actually missing or repeated.

Changing the section selector updates only the live timetable/seat checks. It
does not claim that the tree recommended the manually chosen alternative.
Existing registrations are identified before entering allocation competition;
confirming one does not reserve a duplicate seat or alter enrollment records.

The review sidebar keeps detailed tree factors in a collapsible "Why this
recommendation" section. Demo values are explicitly saved estimates rather than
verified opening-day counts. Current checks show the selected section's limiting
room arithmetic (physical places minus enrolled students and pending agreements),
including agreements in cross-listed courses. The tightest lecture/lab resource
is identified when it differs from the section's main room limit. Unknown room
facts are flagged for verification instead of being described as a verified zero.
Neutral, repeated allocator messages and repeated form answers are omitted from
the review popup. A saved department agreement or disagreement supersedes stale
allocator warnings; a preview never rewrites the original model factors.

Each request review also has a read-only "Sections & rooms" reference at the top.
Opening it pins a compact course table beneath the review header while the
timetable and decision controls scroll underneath. The reference follows the
actual request's course, retains its open state and internal scroll position
between reviews, and is rendered again with updated seat counts after decisions.
Section numbers use natural order; green additions, shared totals, and separate
red deductions use the same seat ledger as the main course workspace. The active
timetable preview is highlighted without making the reference an approval control.


## Shared physical seat policy

The website applies `shared-physical-vacancies-v2` to both the live workflow and
walkthrough allocator. A verified room/time group has one shared balance:
physical room capacity minus combined enrollment minus new agreed placements.
Unfilled published places are available: 25/25 + 10/10 in a 40-seat room leaves
5 places; 25/25 + 8/10 leaves 7. An agreement in either cross-listed course
spends one place in that shared balance. Multiple lecture/lab resources are all
checked; the tightest resource limits placement. Unknown/unconfirmed rooms cannot
supply seats. The number 40 is an example, never a replacement for a verified limit.

The same ledger feeds solver resources, approval validation, current sidebar
checks and section cards. Original enrolled counts remain visible; new section
agreements appear as green additions and shared seat usage as a separate subtraction.
Historic capacity plans no longer cap or overwrite the live shared balance.

The walkthrough explicitly caps post-semester enrollment at each published limit
to simulate opening counts, while retaining genuinely underfilled sections. Live
operation uses the supplied enrollment counts without that reconstruction. A
confirmation of an already uploaded registration never spends a second seat.
Tree weights and historical request-time inputs are unchanged; physical feasibility
is enforced by the allocator and current section checks. Existing saved suggestions
can be upgraded with the command above while preserving staff review records.

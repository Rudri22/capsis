# Selected model: 11 inputs (7 base + 4 competition)

Karen selected the 11-input model on 30 November 2026. These 11 are the inputs
the fitted tree actually splits on; offering the other seven changes nothing, so
this model reproduces the fuller model's Fall results exactly: 145 section
suggestions, 108 requested-section matches and 127/188 category agreement. On the
188 Fall requests, after the allocator fixes, it matches more recorded
department decisions (127/188 vs 100/188) and gives more students their
requested section (108 vs 77) than the earlier updated 11-input model, with
slightly fewer staff reviews. These results are retrospective development
evidence, not an untouched future-semester test, and the model still needs a
prospective trial and department review before live use.

The machine-readable contract is `selected_model.json`. The selected tree has
maximum depth five, minimum leaf size five, no class weighting, random seed zero
and a 0.70 new-section threshold. It is the separately retrained 930-request /
470-student model. Updated inputs follow the pinned PR #53 preliminary checks.
Missing values stay unknown and all existing allocator and review policies still
apply.

The allocation role follows [TREE_EXTENSION.md](TREE_EXTENSION.md): reserve
valid requested-section recommendations first, then send only another-section
requests and explicit any-section jokers to the section allocator. Joker
permission overrides every original tree category. The EECE 503P / EECE 798S
identity is applied in both verified terms (one course, shared physical
sections, separate registration CRNs and quotas).

## The 11 inputs

The 7 base inputs are released-tree fields; the 4 competition inputs are built
by `competition_inputs.py` from the department's own rules.

Base (7): `major`, `class_level`, `submit_rank`, `course_total_requests_per_seat`,
`asked_fill_rank`, `asked_room_seats_left_at_open`, `course_unmet_room`.

Competition (4):

| Input | Rule |
| --- | --- |
| `estimated_openings` | Larger of RESIS extra seats (enrolled minus published limit per section, summed per course and semester) and distinct students with a used `EA_CAP`/`EM_CAP` capacity override. Both numbers are kept for checking in `estimated-openings-resis-vs-overrides.csv`. |
| `requested_crn_requests` | Other non-joker requests naming this exact CRN. |
| `higher_priority_competitors` | Other same-section requests that are E4 when this student is not, or equal E4 status and submitted earlier. Clashes are ignored (the student drops the other class). |
| `clash_free_alternatives` | Other sections with no hard failure and no meeting overlap with the student's other courses; overlap with the requested course itself is ignored. |

All 11 are derived inputs, never questions for students to fill in. The
reference department decision is never an input.

`prepare_competition_inputs.py` still builds all seven competition inputs; the
model uses only the four above. The other three (`joker`,
`unresolved_priority_competitors`, `other_course_jokers`) and four base inputs
(`course_level`, `sections_of_course`, `n_clash_free_options`,
`asked_section_registered_requesters`) were offered to the fuller model but never
used in a split, so dropping them leaves every Fall prediction unchanged.

## Selected workflow

From the repository root, in the reproducible Python 3.12 environment:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/run_selected_from_branch.py --output local-output/selected-system-run
```

One command: it prepares shared Fall sources, builds the updated inputs, builds
the competition inputs, trains the 11-input model, and runs checks → tree
→ allocator on the 188 Fall requests. It never registers a student or opens a
section.

For already verified prepared sources, the steps are:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/prepare_updated_inputs.py --run <prepared> --output <updated>
.\.venv\Scripts\python.exe last-and-final-system/prepare_competition_inputs.py --updated-inputs <updated> --run <prepared> --output <competition>
.\.venv\Scripts\python.exe last-and-final-system/train_selected_system.py --updated-inputs <updated> --competition <competition> --output <models>
.\.venv\Scripts\python.exe last-and-final-system/run_selected_model.py --run <prepared> --updated-inputs <updated> --competition <competition> --models <models> --output <results>
```

The selected runner validates the fitted model's inputs, recipe and cohort, and
checks that the competition features match the trained model. The low-level
comparison runner still supports `--schema both`, `11` or `34` for research, and
`--schema selected` with `--competition` for the selected model.

### Plain-English decision explanations

Every selected run also writes `decision explanations.xlsx` (and a matching
`.csv`) into the results directory: one row per request with the student's
requested section, the model's recommendation, what the system did, and a
staff-friendly reason for the recommendation. The reason is the decision
tree's own root-to-leaf path turned into plain sentences (no symbols or
thresholds), so it is the model's actual reasoning, and it is produced for
whatever term the pipeline runs — not just Fall. To regenerate it on its own
from an existing results directory:

```powershell
.\.venv\Scripts\python.exe last-and-final-system/explain_decisions.py --results <results> --models <models> --output "<results>/decision explanations.xlsx" --term-label "Fall 2027-2028"
```

## Results and open items

On the 188 Fall requests: 145 section suggestions, 108 requested-section
matches, 43 requests to staff review, room-occupancy gap 18.75 (department
18.10). Known open items (also in `selected_model.json`):

- Retrospective only; a prospective trial on a new term is still needed.
- The tree never predicts rejected or new-section; those stay staff review. It
  misses the department's 7 rejections and 7 new-section cases.
- Always predicting "requested section" scores 128/188, one above this model.
- RESIS and override openings disagree in most courses and need reconciliation
  (for example EECE 442 in Fall 2025-26: 101 RESIS extra seats vs 33 overrides).
- The allocator still treats only explicit "all sections" requests as jokers;
  the joker input additionally counts note-based and no-preference requests.

Generated models and student-level evidence stay in ignored `local-output/` and
must not be committed. New experimental analysis stays under `experiments/`.
Website integration is separate and is Rudy's work.

# Experimental course-aware tree — not the selected model

Karen authorized this experiment to expose the existing department competition
rules to the tree. The selected updated 11-input model, its artifact and the
deployable system contract remain unchanged. This experiment adds nine inputs
to those eleven, producing a separately labeled **20-input experimental tree**.
All new preparation, fitting, adapters and tests live under `experiments/`.
The system does not import this folder. Nothing is committed or pushed by the
experiment runner.

## Labels and sources

- **Existing selected input:** one of the eleven unchanged selected inputs.
- **Experimental addition:** an additional input offered only to this candidate.
- **Reference category from department data:** the unchanged approved
  training/evaluation target, exported separately from model-facing inputs.
  Some categories rely on indirect or assumed evidence; they are not all direct
  written staff decisions. No allocator-generated labels.
- **Tree prediction:** the learned category, before reservation or allocation.
- **System suggestion:** a checked CRN after the unchanged tree-extension flow.
- **Staff review:** unresolved evidence, capacity, ties or an advisory overlap;
  it can accompany a suggestion. A suggestion is not a registration.

Each generated `feature-catalog.json` labels all twenty inputs with a readable
name, source/meaning, unknown handling, missing counts in training/Fall and
whether the fitted experimental tree actually uses it in a split.

The nine additions are:

| Input | Meaning |
| --- | --- |
| `asked_free_seats_at_open` | Existing estimated registration-quota space at opening, added from the larger prepared schema. The historical preparation reconstructs it from archived enrollment, later verified placements/used capacity overrides and exclusion of the student's own final seat. It is not a directly recorded opening snapshot. |
| `competition_any_section` | Explicit joker permission, using the selected replay's exact recognizer. |
| `competition_requested_crn_requests` | Other whole-batch requests explicitly including the requested code-specific CRN. |
| `competition_requested_physical_section_requests` | Other whole-batch requests for the same physical section, including confirmed paired registration codes. |
| `competition_higher_priority_requests` | Conservative count of explicit same-section requests known to precede this request under academic/clash priority and submission tie-breaking. |
| `competition_unresolved_priority_requests` | Explicit same-section requests whose relative priority is unresolved. |
| `competition_course_joker_requests` | Other same-code jokers: potential demand, without inventing their future section. |
| `competition_course_unknown_preference_requests` | Other requests in the physical course whose valid section preference is unknown. |
| `competition_not_hard_failed_alternatives` | Other distinct physical sections with no observed hard failure in PR53 preliminary checks. Warnings and advisory clashes are still possible. |

This is an end-of-batch decision model. Whole-course request facts are available
before decisions; requests from other terms are excluded. A request never
counts itself. All available source requests participate in demand counts,
including those not selected for model fitting. Unselected peers without
preliminary checks have unresolved priority rather than invented eligibility.

Known academic precedence can sometimes be established despite unknown clashes.
Otherwise unknown clashes/classes or missing/equal timestamps keep the
comparison unresolved. The higher-priority count is a lower bound, not a winner
label. The optimizer maximizes access before priority, so this count is not an
allocation simulator. Within-term E4/non-E4 comparison is shared by both
semesters; no semester field or semester-priority flag becomes a tree input.
E4 is not assumed to prove graduation this term.

Missing/multiple particular CRNs do not become jokers or one guessed requested
section. Shared EECE 503P/798S physical sections are counted once; registration
codes and quotas remain separate. Existing approved opening-seat definitions
are preserved. This builder introduces no new post-placement subtraction and
does not call the optimizer. It copies the inherited reconstructed seat
estimate; its eight new competition/check counts do not read decisions.
Historical preliminary clash checks remain
unknown, as documented by the existing preparation.

## Fixed experiment and verification

Both models use the same 930 training requests from 470 students. The candidate
uses the selected recipe without a parameter search: depth 5, minimum leaf 5,
no class weighting, seed 0 and new-section threshold 0.70. Earlier-term
validation fits only earlier terms and removes students overlapping the
validation term. The same 188 Fall requests from 145 students are a previously
examined retrospective development comparison, not a fresh future test.

Both full-system arms use identical raw requests, preliminary checks, capacity
resources, allowances and priorities, verified by a shared evidence digest.
Regular requested recommendations reserve first. Only another-section requests
and jokers enter the section allocator; joker permission overrides all original
tree categories. The control must reproduce the current selected replay.

The research adapter supplies the twenty experimental inputs and artifact only
inside its isolated replay. It never broadens the core predictor's strict
eleven-input contract. Its output names identify the actual twenty-input model;
the shared runner's reference-input diagnostics are explicitly labeled as such.
The readable tree and node export use the actual 0.70 threshold and label
missing-value directions, rather than showing raw majority labels as decisions.

### Reference-label confidence

The inherited `label_flagged` field marks **267 of 930 training labels** and
**65 of 188 Fall labels** for schedule-derived or assumed-section evidence.
A flag does not prove an error. Conversely, an unflagged row is not a fresh
independent human certification. Two training source identities remain
unresolved; their approved labels are retained without guessing a source link.
The experiment does not relabel or discard these requests.

`reference-label-audit.json` reports this distinction. Private
`reference-label-provenance` CSVs show the approved reference category, inherited
review flag and available raw evidence source/confidence/section basis. Raw
evidence categories may differ after existing preparation rules, including
new-section classification; differences are exposed rather than silently
described as errors or newly certified labels. These provenance columns are
never tree inputs.

## Reproduce locally

From the repository root, choose a new output directory:

```powershell
.\.venv\Scripts\python.exe experiments/scripts/run_course_aware_tree.py --run local-output/final-comparison/original --updated-inputs local-output/course-identity-correction/updated --output local-output/course-aware-tree-new-run
```

Generated models, input rows, department labels, provenance and the full
188-request comparison stay under ignored `local-output/`. The runner rejects
other output locations. Its public-facing HTML/JSON are aggregate reports;
private row exports are clearly prefixed `private-`. Source code, raw data and
the selected artifact are fingerprinted and checked unchanged.

## First observed tradeoff

| Measure | Selected 11 inputs | Experimental 20 inputs |
| --- | ---: | ---: |
| Category agreement with recorded department labels | 100/188 (53.2%) | 123/188 (65.4%) |
| Full-system course suggestions | 134 | 123 |
| Preferred-section matches | 77 | 120 |
| Requests without suggestion | 54 | 65 |
| Review flags, including suggested requests | 56 | 65 |
| Physical room gap, same 20 courses; lower is more even | 19.75 points | 19.36 points |
| Requested-section capacity reviews | 19 | 27 |
| Students with overlaps between new proposals | 1 | 0 |

The experiment gains course suggestions for 13 requests and loses them for 24.
It gains 43 preferred matches and loses none. Earlier-term category agreement is
lower for the candidate in both checks: 54.6% versus 57.2% on 202610 and 56.1%
versus 61.1% on 202620, using the same purged training populations per arm.
Main and scenario room checks pass for both arms; their stage optima are
established. Five of the nine additions are used in fitted splits; merely
offering a priority input does not prove the tree learned that rule.

**Decision: no replacement selected.** Preferred matches improve, but total
access and review workload worsen, and the intended reduction in unfulfillable
requested recommendations is not demonstrated. These tradeoffs need department
assessment. Higher category agreement on Fall does not establish a better
overall model or future performance.

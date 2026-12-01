# Experiments log — how the selected model was chosen

This is the trail of tests run before selecting the model, in order. All
evaluations use the same 930 training / 188 Fall requests. The selected model
and system live in `last-and-final-system/`; this folder holds the research
behind that choice. Retrospective figures are development evidence, not a
prospective trial.

## 1. Input preparation: original vs updated
Compared four configurations — the 34-input and 11-input trees, each on the
original and the updated input preparation — on the same 188 Fall requests.
Updated inputs recompute affected timetable and capacity fields after the
preliminary checks. See `analysis/four-configurations.json`.

## 2. Tree tuning
- Depth selection and a broader hyperparameter search (`MODEL_TUNING.md`,
  `analysis/training-experiments.json`).
- Chronological (temporal) tuning: choose settings on earlier terms, validate
  on later ones.
- A controlled depth-five experiment (`analysis/depth-comparison.json`).
Result: the broader search and temporal variants did not transfer better to
Fall; the depth-five recipe was kept.

## 3. Category evaluation
Audited the tree's decision-type agreement with recorded department categories
and the reliability of the reference labels themselves
(`CATEGORY_EVALUATION.md`, `analysis/category-analysis.json`).

## 4. Allocator review (PR #53)
Reproduced and reviewed Rudy's PR #68, then fixed the allocator blockers and
re-verified the frozen-model rerun (`ALLOCATOR_REVIEW.md`,
`analysis/allocator-review-summary.json`). Also tested an allocator ablation
(allocator with the tree vs routing-only) — superseded once the allocator
became a strict extension of the tree, so an allocator-only run is no longer a
valid comparison.

## 5. Shared-course correction (EECE 503P / EECE 798S)
Confirmed the two codes are the same offering (shared instructor, rooms, times)
and counted them as one course with shared physical sections, in both verified
terms. Refitted; category predictions unchanged.

## 6. Competition inputs
Designed nine course-aware inputs from the department's rules (capacity from
RESIS and overrides, request competition, E4-then-submission priority, jokers,
clash-free alternatives). On instruction, removed two (same physical-section
count, unknown-preference count) and folded no-preference requests into the
joker definition, leaving seven. See `COURSE_AWARE_TREE.md`.

## 7. The 18-input model and input reduction
Built the 18-input model (11 base + 7 competition) and compared it with the
selected 11-input model. Then reduced inputs with no change to any Fall result:
- 18 inputs → the tree splits on only 12 of them.
- 12 inputs → still byte-identical Fall predictions; the tree splits on 11.
- 11 inputs (dropped `asked_section_registered_requesters`) → byte-identical.
The 11-input model was selected. On Fall: 145 suggestions, 108 requested-section
matches, 127/188 category agreement.

## 8. Does the tree add value, and can the rare classes be recovered?
- Tried to make the tree predict the rare classes (class weighting, lower
  new-section thresholds, deeper trees, upweighting rejected/new). Every variant
  lowered overall accuracy and still recovered 0/7 new-section and 0/7 rejected —
  those cases are unlearnable from the current features.
- Rejection analysis: 5 of 7 rejections were EECE 435L (a lab); the department's
  pattern was E4 in, E3 out, even after expanding capacity. This is a priority
  rule for over-capacity lab seats, best encoded in the optimizer, not learned.
  Full breakdown of what the model gave each of the 7 rejections, why eligibility
  features do not recover them, and why the real error is 3 wrong suggestions
  rather than 7 missed rejections: see `REJECTION_ANALYSIS.md` and
  `analysis/rejection-analysis-7.csv`.

## 9. Section distribution vs the department
Reproduced the department's Fall section-distribution report with the model's
allocator output (`analysis/section-distribution.csv`). Department
columns matched exactly; the model projects at or below department loads in
82 of 88 sections.

## 10. Baselines and a stronger-model comparison
See `BASELINES.md`, `analysis/category-baselines.csv`,
`analysis/model-comparison.csv` and `compute_baselines.py`.
- Category baselines: the model beats stratified-random (45.5%), the previous
  no-competition model (~52%) and per-course majority (53.7%); it ties the
  "always requested section" rule (68.1%).
- Comparison baseline: a tuned gradient boosting model scores higher in grouped
  cross-validation (74.2% vs 69.1%) but lower on the held-out Fall term (64.4%
  vs 67.6%) — overfitting that does not transfer. Random forest behaves the
  same. So the interpretable tree loses no out-of-sample accuracy.

## Status
The selected model is the 11-input decision tree (see
`last-and-final-system/SELECTED_MODEL.md`). Open items: retrospective only, a
prospective trial is still needed; the tree does not predict rejected or
new-section; RESIS and override openings disagree in most courses and need
reconciliation.

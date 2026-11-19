# Development experiment plan — 19 November 2026

## Scope and fixed evidence

Freeze the completed guarded baseline (881 requests, 453 students, seed 0) from
`outputs/guarded/20261119_190051_0c7a99ac/training/`. Match its input hashes,
request/target cohort and all seven outer splits before comparing additions.
The already-inspected 202710 term stays excluded. No raw inputs or labels change.

This study addresses classifier diagnostics. Valid allocation-plan selection is
**pending** verified request-time evidence; classifier improvements do not certify
additional course access, balanced sections or superiority over staff.

## Feature hypotheses, declared before fitting

1. `form-only`: major, raw class answer, error type (the completed baseline).
2. `form-normalized`: replace the differently worded class answers with their
   explicit requested-term level. Example: "E2 going to E3" and "E3" both mean E3.
3. `form-context`: add course level, lab suffix and other topic suffix, derived
   independently from the course label on that same form.
4. `form-course`: additionally encode the requested course itself. This may learn
   course-specific policy; forward and unseen-course diagnostics must be reported.

No catalogue snapshot is added without its applicable historical version. No
schedule, occupancy, staff-tab aggregate, override-derived or outcome-derived
feature enters these profiles. Unrecognized class/course text remains unknown.
The master-form source editing-history assumption remains unresolved.

## Comparisons and bounded search

- Feature ablations use the original depth candidates 2/3/4/5, leaf minimum 5,
  weighting none, new-section threshold 0.70 and the same outer splits.
- Nested search considers the four declared feature profiles; depths 2–6; leaf
  minima 5/10/20; weighting none/mild/balanced; recommendation bars 0.70/0.85.
  Equivalent thresholds reuse a fitted tree. Only the tree is fitted during
  screening. Encoders, category cutoffs and class weights use inner training only.
- Inner selection maximizes four-class macro F1, then balanced accuracy and
  accuracy. Exact ties prefer simpler profiles, shallower trees, larger leaves,
  weaker reweighting and the original threshold. This is a classifier-only
  criterion, not a substitute for the handoff's allocation objectives.
- Refit forest/boosting references on the features chosen within each outer
  training partition. Report all four models on identical outer validation rows.
- Check the same selection procedure at seeds 7 and 42, plus training without
  flagged labels while retaining those validation rows. These are sensitivity
  checks, not extra independent samples for an enlarged headline score.
- Evaluate course-grouped transfer folds with validation students purged from
  training. Report exclusions/insufficient groups rather than fabricate a score.

## Analysis and meeting deliverables

Separate student-crossfit, forward-term and course-transfer results. Include
accuracy, balanced accuracy, macro F1, all class recalls/precisions, confusion
matrices, false grant/denial intentions and clustered uncertainty on matched
crossfit comparisons. Report class distribution shifts across terms.

Keep private predictions, exact fold membership and review cases outside Git.
Publish only aggregate results and input/output/source hashes. Preserve the raw
departmental outcomes. Prioritize grant/reject disagreements for human review,
include agreement controls, and distinguish action intentions from actual access.

For the professor: explain the baseline, each measured feature change, selected
development configuration, limitations, completed allocator-policy experiment and
the specific departmental evidence still needed. Keep balance tolerance zero;
do not merge, deploy, send offers or claim verified CRN allocations.

# Checklist feature experiment, fixed before fitting

This experiment concerns the original full-feature decision tree, not the restricted baseline.
Freeze the exact 930 development request IDs and targets in the original `post_review_75_76`
crossfit predictions. Reconstruct its 34 named inputs using current code; abort on cohort,
target, missing-column or all-missing baseline-column mismatches. The original run has no
input manifest, so identical historical feature values cannot be certified.

Compare current full34 control with full34 plus available checklist evidence and conservative
student-master claims. Unknown is missing, never false. Student claims are separate from
verified graduation, eligibility, repeat necessity, exception approvals and budgets. Do not
derive verified facts from outcomes, staff explanations, merged staff/student note flags,
final schedules, prerequisite counts or a student's major. No new raw IDs or pseudonyms.

Use only development terms 202520, 202610 and 202620. Term 202710 was already inspected;
do not score it, select settings from it or call it a fresh blind test. Do not read live 202720
responses. All data are retrospective: original master editing history and reconstructed
schedule/capacity timing remain uncertified. This study does not establish leakage-free
deployment or real allocation superiority.

One bounded comparison: seed 0; five outer student-grouped folds with five inner grouped
folds selecting tree depth from 2/3/4/5 by accuracy (ties smaller), minimum leaf 5, no class
weighting, fixed new-section threshold 0.70. Encoders and extra-field availability selection
fit inside each inner and outer training partition. Exclude all-unknown or constant extra
columns, so empty facts cannot change random-forest feature sampling. Fixed forest
(500 trees, leaf 5) and boosting (depth 4, rate .05, 300 iterations, no early stopping) are
references on both profiles, without outer-score tuning.

Also evaluate each later development term using earlier terms only, purging every evaluation
student from training. Keep these two chronological results separate from grouped crossfit.
Report accuracy, balanced accuracy, macro F1, per-class precision/recall, confusion matrices,
unflagged-label accuracy, majority floor and paired student bootstrap intervals. Save exact
fold membership, probabilities and fitted fold models for later staff explanations.

Freeze source/code/output hashes, package versions and the prepared feature table before
fitting. Abort on hash changes. Preserve source labels, raw forms, schedules, deployment and
the canonical allocator. This classifier must not remove feasible allocation options.

Twenty-two explicit request-level verified checklist fields are accepted through
an identity-matched evidence table with archived source, availability, cutoff and verifier
references. Timestamp validation checks recorded evidence; it does not independently certify
the source. Candidate-section checklist fields belong in the separate option evidence and
allocation comparison, not one ambiguous value copied into a request classifier. Those
comparisons remain pending staff evidence. No observed metric increase makes missing facts
available or completes department validation.

# Protocol: Do all 34 inputs help the selected tree?

Committed before the described run. Scope: exploratory development analysis only; do not score 202710, refit the final deployable tree, change the selected model, or use the full-data-selected 11-feature set as an unbiased test.

## Question

How does the original 34-input approach compare with a tree retrained on (a) training-fold-selected features and (b) the 11 inputs that appeared in the previously inspected final depth-4 tree?

## Data and splits

Use the integrity-checked original34 private backup, 930 requests and the five saved student-grouped outer folds. Validate request identities, recorded labels, input schema, source hashes, and student separation. The comparison reuses data already explored during development. It is not a new blind test, and the previously selected depth-4 configuration informed this protocol.

## Arms

1. **full34:** all original 34 inputs, with depth chosen on inner student-grouped folds.
2. **nested selection:** within each inner training split, fit a depth-4 selector on the 34 candidates; select the original features it uses, then fit/evaluate each candidate reduced tree on the corresponding inner validation split. Choose depth from the pooled inner predictions. For the outer fit, refit the selector using outer training data only and retrain the selected-depth tree on that outer training data. The chosen features and their count can differ by fold. Selection uses no outer validation rows.
3. **fixed11:** use the 11 features seen in the original full-development fitted tree. These features were identified using all development records. This is a post-hoc sensitivity check with potential selection bias, not an independent estimate. Inner grouped cross-validation selects depth.

All three use the same outer folds, minimum leaf 5, no class weights, seed 0, candidate depths 2–5, smallest-depth tie break, and 0.70 new-section recommendation threshold. Categorical encoding is fitted only on the training portion of each fit. The selector's depth 4 was chosen before this run based on the existing full-data tree, so even the nested arm is exploratory.

## Evaluation and interpretation

Before interpreting, verify the full34 outer predictions against the saved original predictions and disclose any mismatch; matching overall accuracy alone is insufficient. Report accuracy, balanced accuracy, macro F1 and per-class recall for all arms; include fold feature counts. Compare reduced arms with full34 using paired student-bootstrap intervals (10,000 resamples, seed 20261128), conditional on saved fold predictions without model refitting.

No change in accuracy does not prove a feature is useless, especially when inputs are correlated or the tree has limited depth. The nested arm assesses a particular selection-and-retraining procedure, not the universal usefulness of the final 23 unused inputs. The fixed11 estimate is selection-biased. Report negative findings and uncertainty. Do not promote any result or touch the saved final tree based solely on this study.

## Implementation

`model/scripts/compare_tree_features.py` reads the verified private ZIP and a code directory whose four required source files match the backup manifest. It writes only aggregate results to a new local JSON file; request-level features and predictions stay private.

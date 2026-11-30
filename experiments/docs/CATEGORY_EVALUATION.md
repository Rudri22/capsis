# Category error investigation and reference score

On 30 November 2026 Karen confirmed with staff that the supplied data is
available at request time. Accept this availability confirmation. It does not
fill missing entries or assign the two unresolved training source identities.
The existing approved feature values, labels and missing-value handling stay
unchanged in this evaluation. This confirmation supersedes earlier statements
that request-time availability itself had not been confirmed by staff.

`category_evaluation.py` reports precision, recall, F1, actual/predicted counts,
the confusion matrix, overall agreement and equal-category metrics. Its simple
reference predicts the most frequent **training** category for every Fall
request. It never selects that category from Fall labels. It evaluates category
agreement only and does not bypass the tree, run an allocator or approve seats.
`compare_input_versions.py` now includes this reference and per-category results
in every new four-configuration report.

`audit_category_performance.py` explains the four frozen trees. It verifies
training/preparation/model fingerprints, reproduces their saved Fall predictions,
counts the training labels in each reached leaf, and saves exact decision paths
including learned missing-value routes. It also inspects course/term label
history and compares ordinary argmax with the stored new-section threshold.
Leaf label fractions are not calibrated staff-acceptance probabilities.

The baseline depth differs between schemas. To avoid attributing a depth effect
to input count alone, the audit reproduces all original depth candidates
(2, 3, 4, 5) on the same student-grouped training development folds, fits each
encoder inside its fold, and verifies every accuracy against saved training
metadata. It reports per-category recognition at matched depths. These folds
participated in the original selection, so their scores are development scores,
not independent test estimates. No new fitted model is saved or selected.

Example, from the repository root with the saved local runs:

```powershell
.\.venv\Scripts\python.exe experiments/scripts/audit_category_performance.py --run local-output/final-comparison/original --updated-inputs local-output/final-comparison/updated --original-results local-output/capacity-corrected/original --updated-results local-output/capacity-corrected/updated --output local-output/category-audit-new
```

Choose a new output directory. Outputs are a private HTML explanation, a JSON
audit and a case-review CSV with blank assessment/reason fields. The cases cover
recorded alternative/new-section labels plus predictions in either category,
so false alarms are retained as well as missed cases. Request IDs are retained
for internal verification; raw student identities are not exported by this audit.
Do not commit generated outputs. The audit changes no allocator rules,
staff-review treatment, existing models, inputs, outcomes or registrations.

Fall has already been examined. The audit can explain observed errors and guide
the next training-only experiment; it cannot establish future improvement.
No conclusion about changing the role of the tree is included.

## Fixed-depth full-system comparison

`train_fixed_depth.py` fits the depth-five diagnostic on the same 930 training
rows, with baseline leaf size 5, no class weighting, threshold 0.70 and seed 0.
The original/updated 34-input baselines use depth four. The 11-input baselines
already use depth five and serve as unchanged controls. Run each new model
directory through `run_prepared_fall.py` into new results directories, then use
`evaluate_depth_comparison.py` for paired gains/losses and room balance. The
study's local `protocol.json` records settings and baseline fingerprints before
candidate fitting and allocator evaluation. No parameter is chosen from these
new Fall results and no replacement is adopted automatically.

The comparison requires identical ordered source facts and capacity resources,
checks main and historical-expansion room audits, and requires the 11-input
controls to reproduce their original categories, section proposals and reviews.
All model figures are suggestions; department figures are recorded placements.
New-section predictions are reported separately from actual sections needed.

Physical-room balance uses complete corrected resources for all required
meetings and overlapping room users. Its common scope is 21 multi-section
courses. EECE 380 and EECE 435L are excluded from that mean because additional
archived sections retain flagged negative original estimates, while all their
requests remain in placement/preference/review counts. Earlier 23-course room
diagnostics have a different scope; their absolute gaps must not be compared
directly. Course-level exclusions and published-limit balance are explicit in
the JSON/CSV results. Generated models and student-level results remain local.

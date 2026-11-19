# Primary audit: original full-feature decision tree

The primary audit is the original 68.3% full-feature decision tree, not the
restricted baseline models. Its recorded development crossfit predictions cover
930 requests and use 34 inputs. Existing predictions are frozen; no model was
refitted and no historical label or source file was replaced.

The selected semester remains 202620 (Spring 2025-26), chosen before inspecting
this model's semester performance. The original saved cohort has 285 requests
from 204 students across 39 courses; the 75 other original semester requests are
listed separately for reconciliation.

| Primary-tree audit group | Requests |
|---|---:|
| Tree grant/reject disagreements against saved targets | 16 |
| Saved-target/current-source label-version differences | 26 |
| Agreement controls (tree and both label versions agree) | 20 |
| First pass | 62 |
| Follow-up action disagreements | 60 |
| Other retained full-cohort requests | 163 |
| Complete saved semester cohort | 285 |

The groups reconcile: 62 + 60 + 163 = 285. Primary review sampling uses the tree
only. Saved forest predictions are included as reference observations and do not
select this packet's cases. The older restricted packet remains a separately
labelled diagnostic reference; its 253 requests are not substituted for the main
model's 285-request cohort.

## Label-version audit

Across all 930 saved requests, 33 evaluation targets differ from today's source
actions: 5 in 202520, 2 in 202610 and 26 in 202620. Both versions are retained in
Full_comparison and Target_versions; neither is automatically treated as correct.
These may reflect historical cleaning rules, changed interpretations or source
issues. Evidence is required to determine the reason. No corrected target or new
accuracy is silently generated.

## Provenance and explanation limits

The original folder has no training-input hash manifest, individual fold
membership or fitted per-fold tree objects. We can audit its saved predictions;
we cannot independently certify its original training inputs or recover the
actual out-of-fold decision path from the all-development refit tree. The packet
marks those paths and leaf supports unavailable. Current source uncertainty flags
are labelled as current metadata rather than asserted to be the original flags.

Of the 285 cases, 284 have partial final-schedule reconstructions and one has no
final schedule. These do not certify complete request-time inputs. The whole-term
observed inventory still has 185 section rows and 17 public-limit conflicts; the
saved cohort has 1,422 candidate observations. Staff reasons, exact feasible CRNs,
real access/balance and violation counts remain pending evidence. The original
68.3% is a recorded historical result, not fresh validation or proof of superiority.

## Next step and handoff

Use the primary tree workbook for the staff audit. Begin with the 62 first-pass
cases, recording the actual request kind, dated evidence, independent reason and
any uncertainty. Resolve the label-version differences explicitly. Then compare
actual department/model CRN plans only where the common request-time facts are
verified. Preserve historical outcomes and version human adjudication separately.

The restricted-model workbook is a baseline comparator, not the main assignment.
No retraining, 202710 scoring, live-semester change or completed staff adjudication
is claimed. Private workbooks, predictions, source mappings and case details stay
out of Git. See [STAFF_REVIEW.md](../../STAFF_REVIEW.md) for both workflows.

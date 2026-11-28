# Staff review: Is the selected tree useful and understandable?

Status: draft study guide. No staff review, model run or usability result has been completed by this document.

## Purpose

Assess whether explanations from the selected 34-input decision tree help staff assess recommendations, and identify cases where a model suggestion is reasonable, unsafe, unclear or unsupported by the available facts. The selected model is documented in [selected_tree/README.md](selected_tree/README.md). The result is not a proof of deployment readiness.

## What exists today

- The selected full-development tree has depth 4, minimum leaf size 5 and a new-section recommendation threshold of 0.70.
- Its training script [fit_selected_tree.py](../../scripts/fit_selected_tree.py) writes a private tree.joblib and tree_rules.txt using scikit-learn's export_text. The private artifact is needed to inspect its actual decision paths.
- [score_selected_tree.py](../../scripts/score_selected_tree.py) writes private predictions and a staff advisory that routes raw rejection predictions to human intervention. The scripts alone do not establish that the website currently displays a per-request explanation for this model.
- A text export displays fitted-tree structure. The actual recommendation logic, including the new-section threshold, must also be represented when explaining an output. Tree branch paths describe the model's calculation, not the full academic justification or a causal explanation.
- Do not use the final refit tree to invent the historical path for an out-of-fold prediction: that prediction came from a separate fold-specific fit. Use the saved fold model and exact features when available; otherwise explicitly mark the historical explanation unavailable. A current-tree demonstration can be labeled separately.

## Existing development comparison

The 34-input comparison from [PR #58](https://github.com/Rudri22/capsis/blob/85caf4dcb17e2f10da740465b0a79949d5891ef1/model/reports/catalogue_dependency_20261120/README.md) reports 930 requests in five student-grouped folds. Its tree confusion matrix, ordered feature names, test-fold sizes and selected depths match the selected-tree report; private identity-level verification is still needed.

| Measure | Tree | Random forest | Gradient boosting |
| --- | ---: | ---: | ---: |
| Exact staff-action agreement | 67.74% | 73.23% | 74.41% |
| Balanced accuracy | 55.69% | 63.15% | 68.49% |
| Recall: requested section | 85.63% | 84.70% | 83.21% |
| Recall: another section | 31.10% | 38.76% | 46.89% |
| Recall: new section | 59.35% | 85.81% | 83.87% |
| Recall: rejection | 46.67% | 43.33% | 60.00% |

The labels are historical staff actions, not a direct measure of whether an allocation is better. Percentages in the rejection class are based on 30 cases. These are development results, not the Fall 2026–27 test; inputs derived from final records should be described in accordance with the professor's approved methodology and the intended decision time.

## Proposed review

This is a bounded initial review, not a powered usability trial. Have department staff review a small feasible sample from existing private records and document who participated, their roles, and how cases were selected. If the [existing 300-case mismatch review](selected_tree/mismatch_review.md) is used, include its disagreements and clearly report that such a sample is not representative of all requests. Include some agreement controls. Where feasible cover requested sections, alternative sections, new sections and review-queue/rejection cases.

For each selected case:

1. Present the available facts and provenance; identify any unknown or reconstructed information. Where possible ask staff for their preliminary assessment before showing either the historical staff decision or the model recommendation.
2. Reveal the model recommendation and, only when available from the relevant actual fitted model, its decision path, input values, training-leaf support and actual recommendation threshold. Record if the reviewer previously saw the outcome or cannot be blinded.
3. Ask staff whether the explanation is understandable, which facts matter, whether any constraints or policies are missing, and whether the suggested action is feasible and acceptable.
4. Reveal the recorded department outcome and ask whether the model difference is a reasonable alternative, an error, affected by incomplete/incorrect information, or unresolved. Allow multiple categories and record rationale.
5. Record any safer alternative or manual-review requirement. Do not change training labels solely because a reviewer preferred an alternative plan.

A case-level explanation for the final full-development tree is an explanation of that final tree. It must not be called the explanation for a historical out-of-fold prediction unless the actual corresponding fold model and inputs were saved.

## Case sheet template — private

| Field | Entry |
| --- | --- |
| Pseudonymous case key / semester | |
| Why selected / sampling group | |
| Evidence available at the chosen decision time | |
| Reconstructed, missing or disputed facts | |
| Relevant schedule, capacity, eligibility and approved exceptions | |
| Staff assessment before outcomes are revealed | |
| Model artifact / code version / decision threshold | |
| Suggested action / actual path, if available | |
| Explanation source: actual fold model, current refit, or unavailable | |
| Historical staff action, revealed after initial assessment | |
| Feasibility and policy constraints checked / unchecked | |
| Reviewer verdict and reason | |
| Could the requested section be granted without harming agreed constraints? | |
| Prior outcome exposure / blinding limitations | |
| Follow-up evidence or proposed correction | |

Keep student-level records and model artifacts private. Report only approved aggregate information. Section-placement comparisons require an actual feasible candidate and capacity checks; the four-action tree does not independently identify a concrete alternative section.

## Usability and comparison

Record task completion, time if measured consistently, questions asked, and a short explanation-quality rating. Request permission to record any video and use synthetic or otherwise authorized screen data. A staff-use video demonstrates the session; it is not independent evidence of accuracy or time saved.

Do not claim the tree is preferable to the higher-scoring models simply because it is a tree. If possible, compare staff understanding and decision quality for the same cases using the tree's real explanation and a comparable explanation from a stronger model. Use consistent information and ordering; otherwise report tree usability descriptively and state the comparison remains incomplete.

## Review outputs

- Number and selection of cases, reviewers, and agreed evaluation criteria.
- Counts of understandable explanations, accepted/changed/unresolved recommendations, and missing facts. Do not interpret small convenience samples as population estimates.
- Examples of policy or data issues, shared only with permission and without student identifiers.
- Open questions, suggested improvements, and the limits of the exercise.

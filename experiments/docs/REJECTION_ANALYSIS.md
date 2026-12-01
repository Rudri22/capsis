# Rejection analysis — the 7 Fall requests the department rejected

The selected 11-input model never predicts "rejected" (it predicts that class
for no request). This looks in detail at the 7 Fall requests the department did
reject, what the model did with them, and why a learned rejection is not the
right fix. Data: `analysis/rejection-analysis-7.csv`.

## What the model gave the 7 rejections

| Request | Course | Class | Rejection reason | Tree predicted | System outcome |
| --- | --- | --- | --- | --- | --- |
| 202710-0004 | EECE 480L | E2 | course over capacity | requested section | staff review |
| 202710-0072 | EECE 435L | E3 | course over capacity | requested section | staff review |
| 202710-0076 | EECE 435L | E4 | course over capacity | another section | suggested CRN 11421 |
| 202710-0085 | EECE 435L | E3 | course over capacity | another section | staff review |
| 202710-0107 | EECE 435L | E3 | course over capacity | requested section | suggested CRN 11421 |
| 202710-0111 | EECE 435L | E3 | course over capacity | requested section | staff review |
| 202710-0206 | EECE 460 | E3 | prerequisite not met | requested section | suggested CRN 11440 |

- Tree: 5 predicted "requested section", 2 "another section", 0 "rejected".
- System: 4 went to staff review (the allocator could not seat them), 3 got a
  section suggestion.

So the model's real error on the department's rejections is **3 inappropriate
suggestions, not 7 missed rejections** — the safety net (staff review via the
capacity limit) absorbed the other 4. The model is not built to auto-reject
students; routing a doubtful case to staff is the intended behaviour.

## Why these were rejected (mostly a lab priority rule)

6 of the 7 are **capacity** rejections and only 1 is a **prerequisite**
rejection. 5 of the 7 are EECE 435L, the most oversubscribed lab. The
department's pattern there is priority, not pure capacity:

| EECE 435L student class | Placed | Rejected |
| --- | ---: | ---: |
| E4 | 33 | 1 |
| E3 | 1 | 4 |

The department expanded the lab heavily (section 11421 went +21 over its
published seats, and a new section opened), but reserved the expansion for E4
(graduating-priority). So the rejections are an **E4-over-E3 rule for
over-capacity lab seats**, best encoded in the optimizer as a hard constraint,
not learned by the tree.

## Why adding features does not fix it

The data already contains eligibility and lab signals (`rule_n_prerequisites`,
`rule_needs_senior`, `rule_below_standing`, `rule_required_for_major`,
`is_lab`, …). Adding any of them to the model leaves the Fall result unchanged
and still recovers 0/7 rejections. The reason: these flags do not separate
placements from rejections. Of the training requests flagged `prereq`, the
department **placed 18** in their requested section and rejected only 5. So an
eligibility flag is not a rejection; the department's call depends on judgment
the features do not carry.

`error_type` (the recorded rejection reason) correlates with the outcome, but
it is a processing flag derived from the decision, so using it as a model input
would be leakage. It is deliberately excluded.

## Conclusion

No input feature recovers these rejections, because the department's rejections
are not determined by any available feature — they are priority and judgment
calls. The improvement levers are **not tree inputs**:

1. A lab-specific priority rule in the optimizer (reserve over-capacity lab
   seats for E4), which would turn the two E3 lab suggestions (0076, 0107) into
   non-suggestions.
2. Staff review as the safety net for the rare rejection and new-section cases.

The prerequisite case (0206) is the one genuine eligibility miss; it needs a
reliable prerequisite check, but the current prerequisite flag is too noisy to
act on alone.

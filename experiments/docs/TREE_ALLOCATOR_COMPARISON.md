# Historical comparison before tree-extension routing

This historical research compares the earlier joint-routing use of the updated 11-input tree with a genuine
tree-off allocator. The selected system's default policy is unchanged. Generated
request rows and detailed checked rules remain in ignored local output.

## Three arms

1. Selected tree plus allocator: ordinary category routing and review holds.
2. Allocator without tree: never invokes the predictor; all checked feasible
   options enter the main joint optimization. Explicit requested sections are
   preferred after access, academic/clash priority and submission order.
3. Routing-only control: removes learned requested-versus-alternative routing,
   but retains the same 14 tree-origin rejection/new-section review holds. This
   isolates section routing; it is not an independent allocator-only system.

All arms retain held-registration review, nonallocating pinned PR53 checks,
prerequisite-off policy, unknown evidence, same semester resources, E4 priority,
advisory clashes, submission-order rules and protected noncohort enrollment.
Their complete requests/options/resources/policy payload has the same hash
after removing only category predictions. Same 188 requests / 145 students;
716 checked options. No recorded outcomes select the tree-off candidates.

The earlier constant requested-category experiment is a different diagnostic:
it still uses requested-category candidate routing. It is not this tree-off arm.

## Observed outcomes on the current Fall cohort

| Plan | Section suggestions | Preferred-section suggestions | Requests with review flags | Physical room gap, points | Known-clashing suggestions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Selected tree plus allocator | 153 | 91 | 35 | 17.6985 | 5 |
| Allocator without tree | 163 | 119 | 25 | 17.7264 | 6 |
| Routing removed; tree review holds retained | 153 | 113 | 35 | 17.8753 | 5 |

All arms have zero observed combined new-proposal overlaps and zero unknown
new-proposal comparisons. Existing timetable clashes remain advisory. Each
main plan and historical-expansion scenario passed recorded room checks and
was proven optimal. Room gaps use the same 21 usable courses; the difference
between section headcounts and shared-room use remains important.

Relative to the selected system, the allocator-only arm gains ten course
suggestions and loses none. It gains 33 preferred sections and loses five.
The routing-only control retains exactly the same suggested requests, gains
26 preferred sections and loses four. These individual tradeoffs are exported
for private assessment rather than hidden behind net totals.

All ten additional suggestions were held for review by the selected tree's
rejection prediction. Historically the department placed six in their requested
section and four in another section. All ten follow one fitted branch supported
by six rejected training requests. This describes the learned pattern; it does
not establish an eligibility rule or authorize automatic approval. Missing
restriction evidence and skipped prerequisites remain visible in the checked
case evidence. Fewer tree-triggered flags alone is not proof of correctness.

The results do not support claiming that the selected tree improves overall
performance on the department's main access/preference goals. The selected plan
has one fewer known-clashing suggestion and a 0.0279-point room-gap advantage
over allocator-only. Any change to its operational role requires assessment of
these concrete tradeoffs; this experiment does not deploy a replacement.
Future-semester performance remains unproven by this retrospective comparison.

## Reproduce from verified prepared evidence

Use a new local directory in place of `local-output/tree-allocator-test`:

```powershell
.\.venv\Scripts\python.exe experiments/scripts/run_allocator_ablation.py --run local-output/final-comparison/original --updated-inputs local-output/final-comparison/updated --models local-output/selected-model/models --legacy-joint --mode selected --output local-output/tree-allocator-test/selected
.\.venv\Scripts\python.exe experiments/scripts/run_allocator_ablation.py --run local-output/final-comparison/original --updated-inputs local-output/final-comparison/updated --models local-output/selected-model/models --legacy-joint --mode allocator-only --output local-output/tree-allocator-test/allocator-only
.\.venv\Scripts\python.exe experiments/scripts/run_allocator_ablation.py --run local-output/final-comparison/original --updated-inputs local-output/final-comparison/updated --models local-output/selected-model/models --legacy-joint --mode routing-only --selected-results local-output/tree-allocator-test/selected --output local-output/tree-allocator-test/routing-only
.\.venv\Scripts\python.exe experiments/scripts/evaluate_allocator_ablation.py --run local-output/final-comparison/original --study local-output/tree-allocator-test --output local-output/tree-allocator-test/review
```

An optional `--assessed-cases` argument to the evaluator accepts the local
three-case Karen assessment. The model is not retrained. The selected arm must
reproduce the saved chosen-model results exactly. Tree-off category markers
have no classification accuracy; no such accuracy is reported.

The research driver temporarily adapts the system in its own process and
restores those adapters. No selected entry point imports experiments or exposes
tree-off mode as its default. The core joint stage's explicit research switch
retains its ordinary tree policy by default. System and experiment checks passed
113 tests, including capacity/held-registration/unknown/clash regressions and
paired gain/loss accounting. Source data, pinned PR53 files and fitted artifacts
remain unchanged. Nothing committed or pushed.

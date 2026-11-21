# Development evaluation after review decisions 75-76

This full development run was completed locally on 15 November 2026 at 15:31 UTC
(17:31 Beirut) using source commit `6cd696155310e17ac9f688928d0a4b4939f72cb0`. All 21 Python source files
under `model/capsis_model` were checked against that revision (line endings normalized).

- [Generated report](report.md): per-class precision/recall/F1, confusion matrices,
  student-resampled 95% confidence intervals, model comparisons and tree rules.
- [Machine-readable results](results.json): the complete aggregate output and configuration.
- [Run provenance](provenance.json): command, package versions, verified source hashes,
  output hashes and a post-run inventory of input file hashes.

Only aggregate evaluation outputs and file hashes are tracked here. Request-level predictions,
student records and private input tables are excluded.

## Command

Run from `model/` with the private data folders available:

```powershell
python -m capsis_model trees --clean "data/clean" --resis "data/resis" --schedules "data/request_time" --department --depths "2,3,4,5" --min-leaf 5 --weighting none --group-by student --new-section-bar 0.7 --seed 0 --out "outputs/trees/post_review_75_76"
```

This runs the tree, random forest and gradient boosting references with student-grouped folds.
It uses no class weights, retains flagged training labels, chooses depth from 2-5, requires at
least 5 requests per leaf, and keeps the new-section recommendation threshold at 70%.

## Refreshed results

| Evaluation | Requests | Tree accuracy | Majority accuracy | Tree balanced accuracy | Kappa | Tree minus majority, 95% CI |
|---|---:|---:|---:|---:|---:|---|
| 5-fold by student | 930 | 68.3% | 57.6% | 55.5% | 0.40 | +10.6 points [+7.8, +13.9] |
| Earlier terms -> Spring 2025-26 | 285 | 68.4% | 55.4% | 51.4% | 0.42 | +13.0 points [+8.1, +18.8] |
| Later development terms -> Spring 2024-25 | 182 | 58.2% | 47.8% | 35.2% | 0.26 | +10.4 points [+4.3, +16.9] |

The tree's accuracy, balanced accuracy, kappa and rounded per-class recall agree with the
previously reported post-decisions-69-73 figures at their published precision. The earlier
PR comment listed 274 forward-test requests; this fresh run has **285**, with its class
counts and confusion matrix in the report. No equivalence of request-level predictions
to the earlier run is claimed.

The reference model scores have changed: cross-fit forest 73.9% and boosting 75.4%;
forward 63.5% and 61.4%; backward 53.3% and 47.8%. The report includes paired,
student-resampled intervals rather than treating every difference as significant.

## Limitations

- Cross-fit tree recall: requested section 87.9%, another section 27.3%, new section 60.0%,
  rejected 46.7%. New-section precision is 87.7%.
- Whole-term rejection recall is 0/25 forward and 0/3 backward. Alternative-section recall
  is 11.1% forward and 0% backward.
- Cross-fit accuracy is below the forest and boosting references. The backward split trains
  on later terms; it is a transfer diagnostic, not a forward deployment simulation.
- The model remains experimental. This run satisfies the requested refreshed development
  evaluation, not an operational-readiness claim.
- Fall 2026-27 (`202710`) was not evaluated. Its earlier disclosed results remain separate;
  any further evaluation on that already-inspected term is retrospective, not a new blind test.

The evaluator did not record input hashes during execution. The input inventory in provenance
was collected afterward while preparing this report, and may include auxiliary exports unused
by the evaluator.

# CAP-SIS model (`capsis_model`), v0.1

The results below are historical measurements using the scikit-learn backend. Environment
setup installs CatBoost and runs synthetic tests; it does not recompute these results or
evaluate the locked final term.

The current website and research adapters use the [shared allocation engine](../docs/shared-optimizer.md).
It locks placement count, priority, preferences and balancing in separate objective stages.
The optimizer descriptions and measurements below document the older experiment,
not fresh measurements or the current allocation implementation.

The modelling half of CAP-SIS, built on the clean tables from `../pipeline` (`capsis_data`). For each
term it:
1. scores every request × candidate section,
2. picks one option per request jointly under shared seat limits (the optimizer), and
3. measures the result against what staff actually decided.

The rule baseline and the ML model go through the same options, the same optimizer and the same metrics,
so any difference comes from the scores (evaluation spec, SCRUM-10).

```
capsis_model/
  data.py        load clean tables; term order; evaluation folds; staff's true choice per request
  features.py    request-time features + graph-derived features (competition, clash-free alternatives, co-requisites)
  scorers.py     RuleBaseline (written rules, provisional weights) and GBScorer (CatBoost if installed, else sklearn)
  optimizer.py   joint decision as an integer program (scipy HiGHS); greedy fallback
  metrics.py     agreement (exact / top-3 / per class / macro), resolution rate, violations, bootstrap, McNemar, win rule
  evaluate.py    runs every scorer on every fold; permutation feature importance
  report.py      results/report.md + charts (aggregates only)
tests/test_model.py   spec worked example, leakage guard, optimizer capacity/clash
```

## Run

```bash
pip install pandas numpy scipy scikit-learn matplotlib     # + catboost (the SCRUM-9 library), picked up automatically
cd model
python -m capsis_model evaluate --clean "../clean" --out "../results"
python -m pytest tests            # or: PYTHONPATH=. python tests/test_model.py
```

The locked test term (Spring 2025-26) is **only** scored with `--final`. Run that once, after every
modelling choice is frozen. Everything below comes from the development terms only.

## Design choices in this version

| Topic | Choice | Why |
|---|---|---|
| Library | CatBoost when importable, otherwise scikit-learn `HistGradientBoostingClassifier` (native categoricals) | CatBoost is the SCRUM-9 decision. PyPI was unreachable where v0.1 was built, so the same interface runs on scikit-learn. Install CatBoost and re-run: the code switches automatically. |
| Framing | One row per (request, option): would staff choose this option? Probabilities are Platt-calibrated on out-of-fold predictions grouped by student. | SCRUM-9. The optimizer adds scores across students, so they must be probabilities. |
| Class weights | None by default (`--weighting` offers sqrt-class and class) | On the development folds, the capped class weights from the spec lowered agreement and did not raise macro agreement. |
| Rejections | Decided by the optimizer when seats run out, not predicted | There are only 37 rejections in 4 terms, 25 of them in the locked test term. |
| Optimizer objective | maximise Σ(1 + score)·x − 0.02·added seats − 0.25·new sections | The +1 makes "help the student" worth more than any seat cost, which is the proposal's goal ("maximise students helped"). Without it, low-probability options were rejected just to save a seat. |
| Baseline score scale | Scaled over the whole term, not min-max within each request | Min-max within a request (spec v1) erases student priority, the main thing the written rules decide. **Spec v2 should adopt this.** |
| Free seats in past terms | published capacity − (final enrollment − students staff placed via the form) | Seats free at request time were never exported (M06). It is a simulation input; it is never in the default feature set and is a feature only under the opt-in `--department` flag (seats at form opening, pending the professor's confirmation). It limits system-level metrics to terms with enrollment (Fall and Spring 2025-26). |
| Clashes | Forbidden in the optimizer (V_time target 0) | Note: 7% of staff's own placements show a clash in the data. These are likely recitations or labs; check with staff. |
| V_acad | Engine available (SCRUM-50), not yet in these results | `metrics.violations(..., rules=Checker.from_clean(...))` computes it. Until the prerequisite, restriction and credit tables arrive, most academic checks report `V_acad_unchecked` rather than a violation. |

## First results (development terms only)

| Fold | Rule baseline | Gradient boosting | GB + graph features |
|---|---|---|---|
| **Cross-fit** (both dev terms, 5 folds by student): exact section / top-3 | 58.7% / 78.2% | 71.3% / 92.0% | **71.8% / 92.0%** |
| Cross-fit, after optimizer (Fall 2025-26): agreement / macro | 57.2% / 30.2 | 61.6% / 38.7 | **62.6% / 39.4** |
| Cross-fit vs baseline (after optimizer) | – | +4.3 pts [+0.4, +8.2], p = 0.035, **wins** | +5.4 pts [+1.3, +9.3], p = 0.010, **wins** |
| **Forward** (train Spring 2024-25 → Fall 2025-26): exact / top-3 | 63.1% / 84.8% | 56.4% / 85.0% | 59.4% / 85.7% |
| Forward, after optimizer: agreement | 57.2% | 55.7% | 55.5% (no significant difference) |
| Backward (train Fall 2025-26 → Spring 2024-25): exact / top-3 | 46.7% / 61.1% | 45.0% / 64.4% | 45.6% / 65.6% |

Resolution rate is 100% for all methods: with up to 8 added seats per section, every request fits.
Neither of the 2 development-term rejections is reproduced.

**How to read this:**
- **The model learns real structure.** With mixed-term training it adds ~13 points of exact agreement and
  ~14 points of top-3 agreement over the rules. Its biggest gains are on "other section" (35% vs 15%) and
  "new section" (45% vs 26%), where the rules always say "give them the requested section".
- **One term of training doesn't carry over to the other season.** Spring 2024-25 relied on new sections,
  while Fall 2025-26 mostly added seats. The real test (train on both development terms → Spring 2025-26)
  is between these two cases.
- **Graph features add about 0.5–1 point so far.** The model relies most on "is this the requested
  section", then earlier requests for the section, clashes, capacity and timing.

## Next steps

1. Install CatBoost on a team machine and re-run, to confirm the numbers hold with the SCRUM-9 library.
2. Get the department's written priority rules and seat-increase limit. Both change the baseline and the
   optimizer, and resolution rate only becomes informative once seats are actually scarce.
3. Build the feasibility rules engine, so V_acad is checked and infeasible options are removed before scoring.
4. Freeze all choices, then run `--final` once on Spring 2025-26.
5. ~~Run the GNN experiment through this same harness.~~ Dropped on 8 November 2026: graph features added
   only +0.5 to +3 points to gradient boosting, so a GNN was not worth its cost. Code kept in `archive/gnn/`.

# CAP-SIS — Results (presentation reference)

End-to-end run of the full system, retrained from scratch, evaluated on the
held-out Fall term and applied to the prospective Spring 2026-27 golden set.
Everything below is reproducible from this branch (`run_full_system.py`,
`run_selected_from_branch.py`).

## 1. The system

Two learned pieces (frozen before the term) + a fixed optimizer:

1. **10-input decision tree** — routes each request to *requested section /
   another section / new section / rejected*. Trained on 930 historical
   department decisions across 3 terms. Leakage-free (no `estimated_openings`).
2. **Standing guard** — overrides to *rejected* when a student's class standing
   is below the lowest the department has ever placed into that course
   (prerequisite proxy; no transcripts available).
3. **Course-ceiling expansion head** — per section: `seats to add =
   min(demand, physical room headroom, course historical ceiling)`. The course
   ceiling is the 90th percentile of that course's past `enrolled − published`
   (e.g. EECE 435L → 22, EECE 451L → 2, EECE 462L → 0).
4. **Optimizer (PR#53)** — consumes tree routing + expansion ceilings, seeds
   sections at real current enrollment, and places students into open or
   expanded seats under hard feasibility (clashes, restrictions) and balance.

Data flow: features → tree → guard → expansion ceilings → optimizer → decisions.

## 2. Reproducibility

Two independent retrains from the committed data produced a **byte-identical
model** (`sha256 6145dfbc…`) and identical Fall predictions. The Spring run is
deterministic (identical output hash across runs). Seed-0, no randomness in the
pipeline.

## 3. Fall 2026-27 (202710) — held-out accuracy

The honest number, measured against the department's actual Fall decisions:

| Metric | Value |
|---|---|
| Category agreement | **123 / 188 = 65.4%** |
| Majority baseline ("always requested section") | 122 / 188 = 64.9% |

Per-class recall (how often the model matches the department):

| Department decision | Model matches | Recall |
|---|---|---|
| requested section (122) | 99 | 81% |
| another section (59) | 24 | 41% |
| rejected (7) | 0 | 0% |

**Reading this honestly:** on raw category agreement the tree is ~0.5 point above
the majority baseline. It is strong on the easy majority ("yes, their section"),
weaker at spotting *another-section* cases, and never predicts the 7 rejections
(which is why the standing guard exists as a separate layer). Category agreement
measures *imitation of past decisions*, not decision *quality* — see §5.

Confusion matrix: `results/fall_confusion_matrix.csv`.

## 4. Spring 2026-27 (202720) — golden set (395 requests)

Prospective term, no ground truth — this is the real-world dry run for the
department to review. With the course-ceiling head feeding the optimizer:

- **236 requests placed by the allocator** (vs 92 with no expansion), **182 of
  them into expanded capacity** the system decided to open.
- **45** already registered; **2** catalogue-rejected; **4** new-section flags.
- **108** over-subscribed beyond the course's historical expansion norm →
  flagged for a department decision (mostly EECE 490, labs, special-topics).
- **Capacity plan:** 62 sections to grow, +230 seats, each capped at its course's
  historical ceiling (`results/spring_capacity_plan.csv`).

Full per-request decisions: `results/spring_full_decisions.csv`.

## 5. Judging accuracy *with* the department (recommended)

Category agreement caps out at "imitates the past." Some model-vs-department
disagreements are the model being wrong; some are the model being *more
consistent* than ad-hoc human calls. The data alone cannot tell which.

To settle it, `results/fall_disagreements_blind.csv` lists the **65 disagreement
cases** with the two candidate decisions labelled only **A / B** (order
randomised, department-vs-model hidden). Ask the department, blind, which call is
better on each. Report the split (model better / worse / tie). The answer key is
`results/fall_disagreements_key.csv`.

This turns the 65.4% from a weakness into the actual finding — e.g. "of 65
disagreements the department judged the model's call better in X, worse in Y" —
and it is only credible if the losses are reported alongside the wins.

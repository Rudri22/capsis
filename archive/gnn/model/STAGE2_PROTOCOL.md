# Stage 2 protocol: GNN vs gradient boosting

Written 31 October 2026, before any real-data GNN result. It fixes how the graph neural network
will be compared, so the comparison cannot be adjusted after its results are seen. The commit
that adds this file is the timestamp.

Stage 1 (development terms only): gradient boosting with graph features agreed with staff
decisions significantly more often than the rules baseline in every valid configuration; plain
gradient boosting did not clear the win rule, and graph features added +0.2 to +2.4 points over
plain gradient boosting, never significantly.

## Training

The GNN is first trained on the synthetic data, then fine-tuned on the real training terms of each
evaluation setup. Fine-tuning never sees the evaluated term or the locked test term (202620,
Spring 2025-26).

## Inputs

The same as the best gradient-boosting run (E4):

```
--resis data/resis --baseline-catalogue --features transfer --catalogue-features
```

The same features become the graph's node and edge features, so any difference comes from the
model, not the information.

## Comparisons

- **Main:** GNN vs gradient boosting with graph features (`gb_graph`), also reported against plain
  gradient boosting (`gb_no_graph`) and the rules baseline, without the department policy. Main
  metric: agreement with staff after the optimizer, dev-crossfit. The dev-forward result
  (Spring 2024-25 to Fall 2025-26) is reported alongside.
- **Secondary:** the same models under the department policy (`--new-sections previous --policy
  --policy-lean 1`), as a check of the full decision system.

## What counts as the GNN winning

The Stage 1 win rule, applied against `gb_graph`: agreement and resolution differences both
>= 0, at least one 95% CI entirely above 0, and zero violations.

## Allowed and not allowed

- **Allowed before the real-data run:** any experimentation on synthetic data, including
  architecture, number of layers, hidden size, learning rate, and the planted-rule check (a
  relational rule the GNN should recover and plain gradient boosting should not).
- **Not allowed afterwards:** changing any choice above after seeing real-data GNN results. Any
  further configuration is reported as an additional run, never as a replacement.

## Final test

After all choices are frozen, every model (rules, gradient boosting, gradient boosting with graph
features, GNN) is evaluated once on 202620 with `--final`. Before that, the team decides in writing
how resolution treats intended eligibility rejections under the policy.

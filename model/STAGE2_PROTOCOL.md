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

## Additional run: GNN without the hand-made graph features

Written 2 November 2026, before any result of this run. It is an additional run, not a
replacement for the Stage 2 result.

- **Question:** can the GNN learn from the graph structure what the 10 hand-made graph features
  give gradient boosting?
- **Setup:** the E4 command with `--gnn scratch --gnn-inputs no-graph`: the GNN reads only plain
  gradient boosting's 33 columns. Models: plain GB, GB + graph, GNN. Seeds 0 to 4.
- **Decision rule (cross-fit, agreement after the optimizer, averaged over the 5 seeds):** the GNN
  learned the relational patterns itself if (1) it beats plain GB on average and in at least 4 of
  5 seeds, and (2) it is at most 1.5 points (the measured noise level) below GB + graph on
  average. Forward is reported but not part of the rule (182 training requests).

## Additional run: request-time schedules

Written 2 November 2026, before any result of this run. It is an additional run, not a
replacement for the Stage 2 result.

- **Data:** final schedules without the sections granted by override decisions
  (`python -m capsis_data.request_time`). On 2 November 2026 the department confirmed that these
  are the students' schedules at request time; if the professor or the department later says
  otherwise, this run is withdrawn. The export covers requesting students only.
- **Same information for every model:** `--schedules` gives GB + graph features two columns
  (requesting students already registered in the option's section; sections in the student's
  own schedule, unknown when no schedule exists) and gives the GNN the same schedules as
  student -registered-> section edges. Plain GB and the rules baseline are unchanged.
- **Setup:** the E4 command with `--gnn scratch --schedules data/request_time`, seeds 0 to 4.
- **Decision rule (agreement after the optimizer):** the GNN with schedules beats GB + graph with
  schedules if in cross-fit it is ahead on average and in at least 4 of 5 seeds, and on Forward
  its average is not below GB + graph's. The value of the schedules themselves is reported by
  comparing each model with its result without schedules, for the same seeds.

## Additional run: all of the department's request-time data

Written 3 November 2026, before any result of this run. It is an additional run, not a
replacement for the Stage 2 result. Karen approved the data list on 3 November 2026.

- **Data (`--department`, `capsis_model/department.py`), on top of the request-time schedules:**
  - Seats at form opening: the section's free seats (Resis public limit minus final enrolled
    minus students placed there by staff, the department's final-minus-granted rule applied to
    section totals) and the seats left in its shared room (Resis room-sharing groups). The
    student's own seat is taken out using their final schedule, so the value does not depend on
    what staff decided for them; students without a schedule file are unknown.
  - The registrar's override log, only grants dated before the request was submitted: capacity
    overrides already given in the section to other students, and the student's own overrides
    this term in other courses. Few capacity grants are dated before the form closes (24 in
    202520, 8 in 202610), so the first column is almost always 0.
  - Unused form fields: the student's "required course" note, the number of submissions, and the
    section's instructor (a category; unseen instructors are handled like unseen courses).
  - Last term's totals for the course from Resis: extra seats staff gave and capacity requests
    (unknown for 202520, which has no earlier term).
  - Not used: decision columns (the answer), `staff_added` (may reflect the decision), the form
    type (same as `is_lab`), credits and same-season section changes (empty in both development
    terms), and the test term until `--final`.
- **Same information for every model:** the new columns go to plain GB, GB + graph features and
  the GNN; the schedules reach GB + graph features and the GNN as in the schedules run.
- **Setup:** the E4 command with `--gnn scratch --schedules data/request_time --department`,
  seeds 0 to 4.
- **Decision rule (agreement after the optimizer):** the GNN with all the data beats GB + graph
  with all the data if in cross-fit it is ahead on average and in at least 4 of 5 seeds, and on
  Forward its average is not below GB + graph's. The value of the new data is reported by
  comparing each model with its result in the schedules run, for the same seeds.

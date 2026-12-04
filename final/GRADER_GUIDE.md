# Grader guide: first ten minutes

## Start here

[Single reviewer entry point](START_HERE.md) lists the current source revision
policy, fresh interface task, automated operational checks and headline replay.

[Team review](TEAM_REVIEW.md) is the short entry point for the 35-point team
assessment. It connects the demo, design follow-up, and fresh reviewer task.

[Final work](README.md) is the release entry point. The [team contribution record](TEAM_CONTRIBUTIONS.md) links each member to their work. The [stakeholder evidence record](STAKEHOLDER_EVIDENCE.md) distinguishes reported confirmations from reproducible checks. CAP-SIS lets EECE
department staff collect course requests, check schedules and shared room space,
inspect a frozen model's recommendation, record decisions/reasons and export them.
The final system is **ten-input tree + downstream allocator**, not an allocator-only
model. Historical alternatives are explicitly under `experiments/`.

**Website model vs. recommendation.** The website runs the frozen 10-input tree so
the Fall results stay reproducible; the recommendation for the next release is the
3-input tree (PR #90, [input-set decision](INPUT_SET_DECISION.md)). The standalone
capacity policy runs in the same prospective trial and is considered before either
tree if it leads on access and balance and passes the safety checks
([prospective protocol](PROSPECTIVE_COMPARISON.md)).

From a clean checkout of `main`, run:

```text
python scripts/check_final_release.py
python scripts/check_review_evidence.py
python scripts/check_tree_offline.py
```

All three should pass. The first two check integrity and consistency, not an
awarded grade. The third needs only the Python standard library (no Django,
Docker or private data): it walks the frozen tree on the committed synthetic
[model-defense cases](results/model-defense-cases.json) and checks each expected
label against the tree and the unfitted capacity rule. It does not rerun the Fall
comparison, which needs the authorized private packet.
[manifest.json](manifest.json) pins the model, policy and release artifacts.

[Open review checks](OPEN_REVIEW_CHECKS.md) records what still needs direct evidence and how to collect it.

## One representative interface task

With Docker and the Compose plugin, run this from the repository root:

```text
docker compose -f compose.grader.yml run --rm --build --service-ports review
```

Open the printed local URL and sign in with the generated synthetic login. Follow
the browser steps below, then press Enter in the terminal to verify the saved
decision. Keep the printed verification output for your review. Each run starts
with an empty temporary database and uses no departmental records.

Without Docker, use Python 3.12 and install `web/requirements-reproduction.txt`.
From the repository root:

```text
python web/scripts/prepare_review_task.py --output .local/my-new-grader-task
python .local/my-new-grader-task/manage.py runserver 127.0.0.1:8132 --noreload
```

The output directory must be new. Read its synthetic `login.json` locally; do not
publish the password. Open `http://127.0.0.1:8132/workflow/requests/?term=1`.
Generate decisions, open EECE 490 and review its request. The expected tree label
is **Another section**, with suggested section 2 / CRN 99002. Agree is disabled
until a section is selected. Preview section 2, then deliberately approve section
1 / CRN 99001 to exercise staff authority. Reload the course and reopen the request.

Expected: the original tree/allocator suggestion stays unchanged, the staff
agreement persists, and the shared physical balance decreases **7 -> 6** across
both EECE 490 and 690. Initial enrollment stays 25 + 8; no registration is created.
The Docker command verifies stored state when you press Enter. For the Python
setup, use a second terminal:

```text
python .local/my-new-grader-task/manage.py shell -c "exec(open('web/scripts/verify_review_task.py').read())"
```

Expected: `all_checks_passed: true`, including the current allocation policy.
The [recorded synthetic UI receipt](../docs/criterion10-ui-receipt.json) and
[screenshot](../output/ui-verification/final-review-agreed.png) show our fresh
headless browser check. It used no personal desktop view or real student data.

## A difficult condition and recovery

Read [room-evidence loss](../docs/criterion8-constraint-results.json): supported
outcomes are **158 -> 103 -> 8 -> 158**. With all confirmed room limits withheld,
there are **zero new suggestions**; the eight remaining outcomes are existing
registration confirmations. Exact restoration recovers the baseline.
[Preference loss](../docs/failure-recovery-audit.json) separately produces
**158 -> 148 -> 158** on ten selected requests across ten courses.
These are controlled tests, not fabricated real staff correction traces.

The [unresolved assignment audit](../docs/unresolved-fall-audit.json) checks the
18 real replay cases that produced no proposed section. A residual-capacity
probe found three additional placements conditional on permission outside the
tree category, with all 150 existing proposals preserved. [Failure trace and historical label correction](../docs/criterion7-failure-analysis.txt)

## Measured comparison and method counts

For criterion 4, start with the [input-set decision](INPUT_SET_DECISION.md).
It shows what the seven extra inputs changed in the paired allocation replay.

The predictor/reference suite contains **eight method families including ours**: four fitted ML families and
four simple/statistical references. Seven deterministic methods plus 20 random
seed runs give 27 base configurations; four neighboring settings give 31 in total.
The table also includes the separately run standalone capacity policy. Its paired result
is outside the 31 suite configurations.

The new naive rule is: **give a requested section if it fits and has verified space;
otherwise staff review**. No unrequested alternatives, learned model, scoring,
balance search or allocator. It processes oldest known submissions first while
checking shared resources and conflicts; missing/equal timestamps do not establish
a verified admission order. Explicit any-section consent is honored.

| Method | Course supported | Reviews | Exact department CRNs | Imbalance ↓ |
|---|---:|---:|---:|---:|
| Decision tree + allocator (deployed) | 158 | 30 | 101 | 28.68 pp |
| **Standalone capacity policy (no allocator)** | **160** | **28** | 90 | **24.73 pp** |
| Previous base-input tree + allocator | 142 | 46 | 73 | 28.05 pp |
| Random forest + allocator | 137 | 51 | 97 | 27.76 pp |
| Gradient boosting + allocator | 135 | 53 | 92 | 28.72 pp |
| Requested-section-only rules (no allocator) | 133 | 55 | 104 | 29.19 pp |
| Always requested + allocator | 133 | 55 | 105 | 29.08 pp |
| Per-course majority + allocator | 120 | 68 | 78 | 27.90 pp |
| Training-frequency random + allocator, 20-seed mean | 107.85 | 80.15 | 67.90 | 27.97 pp |

The complete selected pipeline supports 25 more requests than this naive rule,
with 25 fewer reviews. Access difference +13.30 pp, paired student-cluster 95%
interval [8.29,18.91]. The naive rule matches three more exact department CRNs;
the selected pipeline has a 0.51 pp smaller occupancy gap. These are complete-
system outcomes, not evidence that learning alone caused the gain.

The standalone policy leads on the stated priorities in this retrospective replay.
CAP-SIS retains **26 more preferred-section outcomes** (114 vs. 88) and **11 more
exact department CRNs** (101 vs. 90). The access difference for CAP-SIS minus the
standalone policy is **−1.06 pp** (paired student-cluster 95% interval **−3.65 to
+1.49 pp**). The interval leaves the access advantage uncertain beyond these cases.
Keep the frozen release as supervised decision support and evaluate the standalone
policy first as the simpler replacement candidate. [Paired standalone run](../experiments/model-studies/Retrospective%20capacity%20diagnostics/stronger-standalone-rule.json)

[Comparison](results/baselines/Comparison.txt),
[actual requested-only run](results/baselines/requested-only.json),
[base results](results/baselines/results.json),
[settings/uncertainty](results/baselines/sensitivity.json),
[protocol](../docs/requested-only-baseline-protocol.txt).
Fall was inspected before this reference was designed. Its code/specification
were frozen before its first run; that does not establish pre-Fall design or a
new untouched evaluation. Earlier outcomes and chronology are retained.

## Responsible-ML group follow-up

[Department-paired subgroup analysis](results/fall/subgroup-analysis.md) reports
counts, within-group rates, paired staff decisions and student-cluster intervals.
For example, 14 of 15 unresolved E3 requests and all ten unresolved E4 requests
were department acceptances. These identify handoff risk, not its cause. Interval
overlap is not a test of equality; course mix/eligibility are not controlled.

## Trace every criterion and reproduce the result

[Criterion map](../docs/final-review.json) links all thirteen criteria to source
files, receipts, tests, results and qualifications. [Fall results](results/fall/README.md)
include the complete department/model section vectors with explicit zeros.

For criterion 5, the team reports that EECE supplied the real requests,
registration records, and decisions, worked with the team to verify the
decision-time inputs, and reviewed and agreed with the evaluation as presented.
The team reports that Fall outcomes did not inform tree fitting, tree tuning,
or tree selection. Fall was also used to replay and assess allocation policy
revisions. See the [data and test validity
record](../docs/data-validity-check.txt) for the fitting split, evidence scope,
and historical replay details.

The [clean-source receipt](../docs/reviewer-clean-reproduction.json) recovered the
summary, every section distribution and timetable audit in a new environment/DB.
To repeat the historical study, use [the reproduction command](../docs/reviewer-reproduction.txt)
and obtain the authorized private reviewer packet from the team. The packet is
not committed because it contains pseudonymized student schedules; hashes and
aggregate evidence are in Git. If packet access is unavailable, keep that check
open rather than assuming reproduction succeeded or failed.

## What Fall was and was not used for

- **Tree fitting:** the checked fitting tables contain zero Fall requests
  ([split audit](../docs/data-split-audit.json)). 81 students appear in both
  earlier terms and Fall; the tree has no student or request identity input.
- **Tree tuning and selection:** the team reports that Fall outcomes were not used.
  Fall had been inspected in earlier experiments, so this is a team report, not a
  blind-test guarantee ([dated record](../docs/data-validity-check.txt)).
- **Allocator policy:** policy revisions were evaluated on the previously inspected
  Fall replay. The superseded `course-balance-preference-v1` policy scored
  161 supported / 27 reviews / 111 exact CRNs, more than the released
  `tree-classification-preserved-v1` (158 / 30 / 101). It was replaced because it
  allowed departures from the tree's category, not because it scored lower
  ([policy record](../docs/allocation-priority-policy.txt)).
- **Three inputs versus ten:** the earlier-term evidence never touches Fall
  (five-fold agreement 631 vs. 628 of 930; whole-term holdouts 601 vs. 546).
  The access and balance comparison uses the previously inspected Fall replay
  ([input-set decision](INPUT_SET_DECISION.md)).
- **Reported results:** the Fall replay is a retrospective evaluation with
  reconstructed starting occupancy, not an untouched prospective test.

## Material limits

Fall was previously inspected and initial occupancy is reconstructed. Source and
cutoff checks do not establish a new untouched prospective evaluation. Department
decisions can use additional academic information. Staff-use/approval confirmations
are user-relayed; numeric staff time saving is unmeasured. The real flagged-case
correction demonstration remains deferred. The grader's fresh task, independent
verification and the team/individual defenses are not replaced by this guide.

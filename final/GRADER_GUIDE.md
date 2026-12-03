# Grader guide: first ten minutes

## Start here

[Final work](README.md) is the single release entry point. CAP-SIS lets EECE
department staff collect course requests, check schedules and shared room space,
inspect a frozen model's recommendation, record decisions/reasons and export them.
The final system is **ten-input tree + downstream allocator**, not an allocator-only
model. Historical alternatives are explicitly under `experiments/`.

From a clean checkout of `main`, run:

```text
python scripts/check_final_release.py
python scripts/check_review_evidence.py
```

Both should pass. These check integrity and consistency, not an awarded grade.
[manifest.json](manifest.json) pins the model, policy and release artifacts.

## One representative interface task

Use Python 3.12 and `web/requirements-reproduction.txt`. From the repository root:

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
Verify stored state:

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

## Strongest measured comparison

Read [baseline comparison](results/baselines/Comparison.txt),
[aggregate results](results/baselines/results.json) and
[settings/uncertainty follow-up](results/baselines/sensitivity.json).
Every predictor shares the same assignment/safety stage and resource evidence.
Our tree supports 158 requests; default forest 137, boosting 135, always-requested
133, per-course majority 120 and the previous base tree 142. Four neighboring
forest/boosting settings support 135, 140, 137 and 139. No selected weights changed.
Student-cluster intervals quantify within-cohort access variation, not future
performance. Exact department matching and balance are reported separately;
the selected system does not win every metric.

## Trace every criterion and reproduce the result

[Criterion map](../docs/final-review.json) links all thirteen criteria to source
files, receipts, tests, results and qualifications. [Fall results](results/fall/README.md)
include the complete department/model section vectors with explicit zeros.

The [clean-source receipt](../docs/reviewer-clean-reproduction.json) recovered the
summary, every section distribution and timetable audit in a new environment/DB.
To repeat the historical study, use [the reproduction command](../docs/reviewer-reproduction.txt)
and obtain the authorized private reviewer packet from the team. The packet is
not committed because it contains pseudonymized student schedules; hashes and
aggregate evidence are in Git. If packet access is unavailable, keep that check
open rather than assuming reproduction succeeded or failed.

## Material limits

Fall was previously inspected and initial occupancy is reconstructed. Source and
cutoff checks do not establish a new untouched prospective evaluation. Department
decisions can use additional academic information. Staff-use/approval confirmations
are user-relayed; numeric staff time saving is unmeasured. The real flagged-case
correction demonstration remains deferred. The grader's fresh task, independent
verification and the team/individual defenses are not replaced by this guide.

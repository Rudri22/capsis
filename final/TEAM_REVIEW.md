# CAP-SIS | Team review (35 points)

For the single submission entry point and verification commands, use [Start here](START_HERE.md).

CAP-SIS helps EECE staff review course capacity requests. It puts each request,
the student's timetable, shared room limits and a model recommendation on one
screen. Staff make and record every decision. Nothing is registered automatically.

| How to check it | Where |
|---|---|
| **Show it** | [Review screen after a staff decision](../output/ui-verification/final-review-agreed.png) |
| **Run it** | One Docker command, below. It uses synthetic data and a generated local login. |
| **Explain it** | This page, then [final results](README.md) and the [model defense](MODEL_DEFENSE.md) |

## Usefulness

**What staff can do differently.** Today staff check each request by hand against
records, seat counts and timetables, one request at a time. With CAP-SIS they:

- see every request for a course in one queue, with a proposed section that fits the student's timetable;
- see when two cross-listed courses share one room, so the same seat is not given twice;
- see why a request needs their attention (missing timetable, no permitted section, standing hold) instead of finding out by checking it manually;
- record a reason with each decision and export a finished course in one click.

**What it addresses.** The department says capacity review recurs every
registration period. Completing all 188 Fall requests took staff about three
full days, and cases needing coordination can take longer. These figures are
department statements relayed by the team, not a timed measurement.
[Stakeholder evidence and status](STAKEHOLDER_EVIDENCE.md)

An independent inspection of the locally available original department archive
found source registration-form responses in four terms. The
[aggregate source audit](results/problem-source-audit.json) records workbook
hashes, deduplicates worksheet copies and checks one redacted EECE 490 source
request. These are raw form-response counts, distinct from the cleaned 188-request
evaluation cohort. It establishes recurring recorded workload, not staff time saved.

**What we measured** on the 188-request Fall archive from 145 students:

| | CAP-SIS | Requested-only handling |
|---|---:|---:|
| Requests with a feasible proposal or an existing registration confirmed | **158** | 133 |
| Left for staff without a proposal | **30** | 55 |
| Added room-capacity violations or known timetable clashes in the supplied records | 0 | 0 |

The CAP-SIS plan leaves 25 fewer requests without a proposal or confirmation
(+13.3 percentage points of course access, 95% interval 8.3 to 18.9). All 188 recommendations are ready in about
16 seconds once inputs are loaded (3 runs: 15.1–16.8 s).
[Results](results/fall/README.md) · [Timing](results/recommendation-timing.json)

**Limits.** The department granted 181 requests. Staff may have had additional
information beyond the inputs available in the CAP-SIS replay.
A simpler capacity rule supported 160 (see below). Staff active time with and
without CAP-SIS has not been measured. [Timing protocol](STAFF_TIMING_WORKSHEET.md)

## Depth: do we need ten model inputs?

1. **Initial result (earlier terms only, no Fall data).** We trained the same tree
   recipe with three inputs (room vacancies at opening, course-wide shortfall,
   timetable-compatible alternatives) and with ten. On five student-grouped folds
   over 930 earlier-term requests, three inputs matched 631 department decisions
   and ten matched 628 (difference +0.32 points, 95% interval −2.30 to +2.88).
   Holding out each earlier term in turn, three inputs matched 601/930 and ten
   matched 546/930.
2. **Follow-up test (same 188 Fall requests, same allocator).** Both trees supported
   158 requests. The three-input plan had a smaller average occupancy gap
   (28.01 vs 28.68 percentage points). The ten-input plan honored 13 more
   section preferences (95% interval for the difference: 3.5 to 10.5 points). That
   is the measurable value of the seven extra inputs.
3. **Decision.** Our success rule puts course access first and room balance
   second. In this replay, the wider tree tied on access and had a larger occupancy gap. So the
   three-input tree becomes the default from the next release, with its
   preference cost reported alongside every result. Among candidates that pass the safety checks, we switch back if the
   three-input tree supports fewer requests, or supports as many with a
   larger occupancy gap. The current walkthrough keeps the ten-input tree so the Fall results
   stay reproducible. [Full decision](INPUT_SET_DECISION.md) ·
   [Training comparison](../docs/training-input-comparison.json) ·
   [Paired Fall counts](../docs/paired-input-outcomes.json)

**An earlier decision that changed how we evaluate.** The first blind Fall test
of the tree matched 67.0% of department decisions, below the 70.3% from always
guessing the most common decision. Investigating that showed a label bug for new
sections. After the fix, agreement was still close to guessing. Label agreement remains a diagnostic. We assess the system on feasible course
access, balance and unresolved requests as well.
[Failure history](../docs/criterion7-failure-analysis.txt)

### Would a simpler method be enough?

| Fall comparison on 188 requests | Supported | Unresolved | Exact department CRNs | Occupancy gap, pp |
|---|---:|---:|---:|---:|
| Final CAP-SIS (ten-input tree) | 158 | 30 | 101 | 28.68 |
| Three-input tree + same allocator | 158 | 30 | 91 | 28.01 |
| Standalone capacity rule, no model | 160 | 28 | 90 | 24.73 |
| Three-input capacity rule + same allocator | 148 | 40 | 105 | 29.08 |
| Requested-only rule | 133 | 55 | 104 | 29.19 |

Possibly. The standalone capacity rule led on access and balance. Its access
difference, expressed as CAP-SIS minus the standalone rule, was −1.06 percentage
points (95% interval −3.65 to +1.49). CAP-SIS kept 26 more preferred sections. Against the rule with the same
three inputs, the learned tree supported 10 more requests (interval 1.7 to 9.2
points), so learning helped against that specific rule. The next trial compares
the standalone rule and both trees on a fresh cohort.
[Main comparison](results/baselines/Comparison.txt) ·
[Prospective protocol](PROSPECTIVE_COMPARISON.md)

## Trust: run a fresh case and challenge an assumption

**Run it with Docker.** From the repository root:

```text
docker compose -f compose.grader.yml run --rm --build --service-ports review
```

Open the printed local URL, sign in with the generated synthetic login and go to
the course list (`/workflow/requests/?term=1`). Generate decisions, open
**EECE 490** and select **Review**.

Expected: the tree recommends **Another section** and the allocator proposes
**section 2 / CRN 99002**.
Approve **section 1 / CRN 99001** instead and reload. Your choice persists, the
original recommendation stays visible, both cross-listed courses show shared places
going **7 → 6**, and official enrollment does not change. Press Enter in the
terminal to check the saved state. Every check should pass.

Without Docker, use Python 3.12 and the steps in the
[grader guide](GRADER_GUIDE.md#one-representative-interface-task).

**Challenge it: what if room confirmation disappears before approval?** Use
the Python 3.12 environment from the grader guide and a new output directory.

```text
python web/scripts/prepare_review_task.py --output .local/team-review-challenge
python .local/team-review-challenge/manage.py shell -c "exec(open('web/scripts/challenge_team_review.py').read())"
```

Expected: approval is refused while the room is unconfirmed. After confirmation
is restored, submitting the approval twice uses one seat, not two. An unfinished
course cannot be exported. [Script](../web/scripts/challenge_team_review.py) ·
[Recorded result](results/team-review-challenge.json)

**What you can inspect without our private data:** the code, the synthetic tasks,
all aggregate results and their input hashes. Rerunning the Fall comparison needs
the pseudonymized reviewer packet, shared separately.
[Reproduction guide](GRADER_GUIDE.md#trace-every-criterion-and-reproduce-the-result)

**Known limits.** The Fall archive was studied during development, so it is not a
blind test of the final system. Starting room occupancy in the replay is
reconstructed. Academic eligibility still needs staff judgment. Department and
professor statements are relayed by the team.
[Data validity](../docs/data-validity-check.txt)

## Work completed

[Team contributions](TEAM_CONTRIBUTIONS.md) links each member to their PRs and task
records. Earlier models and allocation policies are kept under
[experiments](../experiments/README.md), including a retrained shared-capacity
candidate that improved validation but was not adopted after its Fall comparison.
The repository does not record measured team-hours.

## Additional executable checks

`python scripts/run_review_checks.py --output .local/my-review-checks` runs eight
fresh synthetic operational cases plus the stale-room/export recovery task.
The real frozen scorer and allocator are used; missing information does not
become a verified seat. [Verification status and scope](VERIFICATION_STATUS.md)

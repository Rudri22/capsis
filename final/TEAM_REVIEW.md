# CAP-SIS | Team review (35 points)

Use this page to **see the application, run a fresh case, and trace one design decision**. Start with the synthetic task below for an independent check that needs no university credentials or student records.

## Usefulness

EECE staff described comparing records, prerequisites, seat availability, and timetable conflicts before replying to capacity requests. They estimated that the process can take several days. CAP-SIS brings the requests into a course list. For each request, staff can see the recommendation alongside the student's timetable, preview a section, decide, record a reason, and export completed decisions. After staff tried the workflow, the department vouched that CAP-SIS would save substantial time, as reported by the project team. This is qualitative staff feedback. [Stakeholder evidence and verification status](STAKEHOLDER_EVIDENCE.md) · [Department workflow and feedback](../docs/application-problem-evidence.txt)

The team reports that the department's current-semester queue has been **under review for weeks and is still unfinished**. In a separate local Fall replay, once the inputs were ready, CAP-SIS generated all **188 recommendations and opened the course list in 15.1–16.8 seconds** (median 15.9 seconds). This measures how soon staff can start reviewing CAP-SIS recommendations. The report about the current queue describes elapsed time, including waiting and coordination. The timing run excludes data preparation, final staff decisions, and notifications. [Timing method and results](results/recommendation-timing.json)

On the 188-request Fall replay, CAP-SIS supported **158 requests** (150 new proposals and eight existing-registration confirmations) and left **30 unresolved**. The requested-only reference supported **133** and left **55 unresolved**. That is 25 fewer requests for staff to resolve without a proposal. Staff still review every final decision. The gain in course access was 13.3 percentage points, with a paired student-bootstrap interval of 8.3 to 18.9 points. The department granted **181**. CAP-SIS added zero room-capacity violations and zero known timetable clashes in the supplied data. The stronger historical capacity rule supported **160**, so the result shows a benefit over requested-only handling and leaves a credible simpler alternative for future testing. [Final Fall results](results/fall/README.md) · [Baselines and stronger control](results/baselines/Comparison.txt)

EECE staff can corroborate the manual workload and the delays described above. Their experience supports the practical need for a single review queue that brings the recommendation, timetable, and seat checks together. The local benchmark measures how soon that queue is ready. A before/after measure of active staff handling time remains open. [Staff timing worksheet](STAFF_TIMING_WORKSHEET.md)

## Depth: keep the tree, enforce shared capacity downstream

1. **Initial problem.** Two cross-listed registration codes can refer to the same physical class meeting. Counting each code independently risks spending the same seats twice. With 40 physical places and 25 plus eight enrolled, both listings draw from seven available places. [Shared-capacity design check](../docs/responsible-ml-evidence.txt)
2. **Follow-up test.** After enforcing shared physical capacity, the team rebuilt three capacity inputs and evaluated a retrained candidate. In that historical comparison, grouped validation improved from **628 to 656 matches out of 930**. On the paired Fall run, supported requests declined from **161 to 158**, unresolved reviews rose from **27 to 30**, and the average room occupancy gap narrowed by **0.31 percentage points**. Both candidates in that study used the same capacity policy. [Retraining experiment and per-section results](../experiments/model-studies/Shared%20Capacity%2010%20v1/README.md)
3. **Decision.** Keep the frozen tree, enforce the shared seat pool in allocation and approval, and prioritize giving a feasible course place. The historical 161/158 comparison belongs to that experiment. The final release uses the later classification-preserving allocation policy and is evaluated separately in the final Fall results above. [Release model and allocator contract](../docs/model-release-pr70.md)

### Would a simpler method be enough?

The [model defense](MODEL_DEFENSE.md) explains the specific job of the decision tree and gives six cases to walk through, including paired examples verified against the frozen scorer and capacity rule.

| Fall comparison on 188 requests | Supported | Unresolved | Exact department CRNs | Occupancy gap, pp |
|---|---:|---:|---:|---:|
| Final CAP-SIS | 158 | 30 | 101 | 28.68 |
| Requested-only rule | 133 | 55 | 104 | 29.19 |
| Three-input capacity rule + common allocator | 148 | 40 | 105 | 29.08 |
| Three-input tree + common allocator | 158 | 30 | 91 | 28.01 |
| Standalone capacity policy, retrospective diagnostic | 160 | 28 | 90 | 24.73 |

The standalone capacity policy led on course access and balance, the first two priorities. CAP-SIS honored **26 more preferred-section outcomes** and matched **11 more department CRNs** than that policy. CAP-SIS minus standalone access was −1.06 percentage points, with a paired student-cluster 95% interval from −3.65 to +1.49. Keep the release frozen for supervised use and test the standalone policy first as a simpler replacement candidate. The equal-input control tests where learning helped relative to a specific three-input rule. [Main comparison](results/baselines/Comparison.txt) · [Capacity and information controls](../experiments/model-studies/Retrospective%20capacity%20diagnostics/Comparison.txt)

The [prospective comparison protocol](PROSPECTIVE_COMPARISON.md) records both frozen systems, the decision-time snapshot, and the evaluation order before a new cohort is available.

## Trust: run a fresh case and challenge an assumption

**Show it.** Open the [synthetic review screenshot](../output/ui-verification/final-review-agreed.png) for a quick view. The same screen is available through the local task below.

**Run it.** From the repository root, use Python 3.12 in a fresh virtual environment. Run these commands with that environment's Python. Choose an output directory that does not exist yet.

```text
python -m pip install -r web/requirements-reproduction.txt
python scripts/check_final_release.py
python scripts/check_review_evidence.py
python web/scripts/prepare_review_task.py --output .local/team-review-case
python .local/team-review-case/manage.py runserver 127.0.0.1:8132 --noreload
```

Open [the local course list](http://127.0.0.1:8132/workflow/requests/?term=1), then sign in using the generated synthetic login in `.local/team-review-case/login.json`. Generate decisions, open **EECE 490**, and select **Review**. The tree recommends **Another section**, and the allocator proposes **section 2 / CRN 99002**. Preview it, then deliberately approve **section 1 / CRN 99001** and reload. Expected behavior: the department's choice persists, the original recommendation stays visible, both cross-listed views show **7 → 6** shared places, and official enrollment stays unchanged. [Fixture, expected inputs, and browser receipt](../docs/criterion10-working-application.txt)

From a second terminal using the same virtual environment, check the saved result:

```text
python .local/team-review-case/manage.py shell -c "exec(open('web/scripts/verify_review_task.py').read())"
```

**Challenge it.** What if room confirmation changes between recommendation and approval? Run this on a second fresh synthetic database:

```text
python web/scripts/prepare_review_task.py --output .local/team-review-challenge
python .local/team-review-challenge/manage.py shell -c "exec(open('web/scripts/challenge_team_review.py').read())"
```

This calls the real Django endpoints using the frozen model and allocator. It marks the requested room uncertain after generation, attempts the approval, then restores confirmation and submits the approval twice. Expected: approval is refused while room evidence is missing, an unfinished export returns 409, and two submissions after restoration reserve one seat. The completed Excel file contains the requested CRN, granted CRN, and note. Official registration and the original recommendation remain unchanged. [Runnable challenge](../web/scripts/challenge_team_review.py) · [Verified result](results/team-review-challenge.json)

The project team also reproduced the challenge from a clean source archive at commit `a0ee4ff`, with a freshly generated synthetic database and the pinned Python dependencies. The two release checks passed in the same checkout.

The separate controlled Fall check falls from **158 to 103** with ten room confirmations withheld. With all room limits withheld, it retains eight existing confirmations and proposes no new seats. Restoring the room evidence brings back the original 158 outcomes and section choices. [Fall recovery report](../docs/criterion8-constraint-results.json)

**Inspect limits and reproduce Fall.** The department supplied and helped verify the evaluation records, as reported by the team. The archive replay reconstructs starting occupancy. Academic eligibility still requires staff judgment. The independent historical rerun needs the separately authorized pseudonymized packet. The aggregate evidence and fresh synthetic task can be inspected without that packet. [Data validity](../docs/data-validity-check.txt) · [Reproduction guide](GRADER_GUIDE.md#trace-every-criterion-and-reproduce-the-result)

## Work completed

The [team contribution record](TEAM_CONTRIBUTIONS.md) links each member to the original PRs and task records. The work can be inspected across [the staff workflow](../docs/current-workflow.txt), the [model and policy release](../docs/model-release-pr70.md), the [earlier experiments and follow-up tests](../experiments/README.md), and the [criterion-by-criterion evidence map](../docs/final-review.json). Those records show the scope and progression of the team's work. The 150 team-hours figure in the rubric is the expected workload for three members. The team did not keep time logs. Its agreed estimate is about 35 hours per week, or about 210 hours over the six active weeks, with the per-member split in the [team contribution record](TEAM_CONTRIBUTIONS.md#estimated-hours).

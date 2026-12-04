# Verified and open evidence checks

This page lists, for each application criterion, what a reviewer can check from
committed files or commands without private data, and what remains open. It
awards no score. Checks blocked by access stay open for review.

| Criterion | Checkable now | Open |
|---|---|---|
| 1. User and problem | Counted workload (188 requests / 145 students, 80 from multi-course students) and the department-described workflow: [problem evidence](../docs/application-problem-evidence.txt). | The traced real case is private. Staff time and the department statements are relayed by the team. Turnaround cannot be computed from the archive, which has no decision timestamps ([open checks](OPEN_REVIEW_CHECKS.md)). |
| 2. Definition of success | Ordered acceptance condition and error consequences: [success criteria](../docs/application-success-criteria.txt). | Recorded on 2 December, after Fall results had been inspected. |
| 3. Current alternative | Requested-only rule, standalone capacity policy and fitted/statistical references on the same 188 requests: [comparison](results/baselines/Comparison.txt). | Reproducing the table needs the private packet. |
| 4. ML design decision | Equal-input tree vs. rule (158 vs. 148) and three vs. ten inputs: [input-set decision](INPUT_SET_DECISION.md), [model defense](MODEL_DEFENSE.md). | The website still runs the 10-input tree; the 3-input recommendation and the standalone policy await the prospective trial. |
| 5. Data and test validity | Zero Fall requests in fitting, student-grouped folds, source hashes: [split audit](../docs/data-split-audit.json), [validity record](../docs/data-validity-check.txt), [Fall usage](GRADER_GUIDE.md#what-fall-was-and-was-not-used-for). | Fall was inspected before allocator policy revisions; starting occupancy is reconstructed. No cutoff-stamped cohort exists. |
| 6. Measured user outcome | Counts, paired differences and student-cluster intervals: [Fall results](results/fall/README.md). | Retrospective cohort only. |
| 7. Failure analysis | 18 no-section cases diagnosed; preference-loss recovery 158 -> 148 -> 158: [failure analysis](../docs/criterion7-failure-analysis.txt), [unresolved audit](../docs/unresolved-fall-audit.json). | Real flag -> staff correction -> rerun not demonstrated. |
| 8. Approved constraint | Room-evidence loss and restoration 158 -> 103 -> 8 -> 158: [constraint results](../docs/criterion8-constraint-results.json). | The professor's approval message is outside Git. |
| 9. Responsible ML | Shared-capacity ledger tests and subgroup rates with intervals: [responsible ML](../docs/responsible-ml-evidence.txt), [subgroups](results/fall/subgroup-analysis.md). | Subgroup handoff concentration (E3/E4) is identified, not mitigated. |
| 10. Working application | Recorded headless browser receipt and screenshot: [UI receipt](../docs/criterion10-ui-receipt.json). | A reviewer completing the [Docker task](GRADER_GUIDE.md#one-representative-interface-task). |
| 11. End-to-end reliability | Ordinary/difficult inputs, repeat approval, stale-room refusal and recovery in the web tests and receipts listed in the [criterion map](../docs/final-review.json). | Web tests need the Django environment. |
| 12. Recommendation and depth | Initial finding -> follow-up test -> changed recommendation: [input-set decision](INPUT_SET_DECISION.md). | The prospective trial has not run. |
| 13. Independent reproduction | `python scripts/check_tree_offline.py` reruns the frozen tree on the committed synthetic cases with the standard library only; the [clean-source receipt](../docs/reviewer-clean-reproduction.json) records the team's fresh-environment rerun. | An independent rerun of the Fall comparison needs the authorized private packet. |

Neither a numeric staff labor saving nor a prospective result is claimed.

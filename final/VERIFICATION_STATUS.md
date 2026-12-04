# Verification status

| Check | Evidence and scope |
|---|---|
| Release integrity | `scripts/check_final_release.py` checks pinned artifacts, policies and result consistency. |
| Evidence consistency | `scripts/check_review_evidence.py` checks links, recorded source hashes and receipt consistency. |
| Fresh operational failures | `scripts/run_review_checks.py` creates separate synthetic databases, runs eight real-scorer/allocator scenarios, and verifies HTTP refusal, recovery, duplicate approval and Excel output. |
| Browser workflow | `web/scripts/reviewer_browser.mjs` and the Reviewer task CI job exercise generation, disabled Agree, section preview, staff override and reload. `verify_review_task.py` separately checks the database. Each run uploads screenshots of every step and a video (`reviewer-browser-evidence` artifact; example: [run 47412356101](https://github.com/Rudri22/capsis/actions/runs/47412356101)). Inspect the actual CI result for the submitted commit. |
| Local compatibility run | [Recorded receipt](results/reviewer-operational-checks.json): Python 3.12.7, NumPy 2.5.5, SciPy 1.18.1. Cached packages were used because this computer could not reach the package registry. This is additional evidence, not the pinned-environment reproduction. |
| Team predictor refit | [Aggregate receipt](results/independent-predictor-check.json): all 26 recorded category-agreement counts matched after refitting the learned alternatives and rerunning the random references from checksum-verified source tables. Exact environment is recorded. This is predictor-level reproduction by the team, not the 158/133/160 placement comparison. The receipt's file name and scope use "independent" to mean a separate refit from checksum-verified inputs; it was run by the team, not by an external reviewer. |
| Historical comparison | `scripts/reproduce_comparison.py` replays the selected system and both operational rules using the private core packet. An independent historical rerun is still open until a reviewer has the packet and retains a successful receipt. |
| Recurring workload | [Original-form audit](results/problem-source-audit.json) verifies registration-form records in four terms, without publishing source rows or claiming measured labor savings. |
| Untouched final-system evaluation | Open. A rerun of inspected Fall data cannot establish this. The prospective protocol describes the required next cohort and decision-time snapshot. |

Source and artifact checks are not substitutes for executing the task. Automated
synthetic checks are not staff-use observations. Historical replay is not a new
blind test. No grade or external reviewer sign-off is awarded by these files.

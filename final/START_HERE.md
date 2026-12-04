# CAP-SIS: review one task, then inspect the comparison

**User:** EECE staff reviewing course-capacity requests. CAP-SIS brings the
request, timetable, shared classroom limits and a proposed response together.
Staff select and record every final decision; the tool does not register students.

Use the exact commit supplied with the submission. `main` is the integration
branch. `codex/final-release` is an older release snapshot and does not contain
every subsequent reviewer improvement. The current walkthrough runs the frozen
ten-input tree; the three-input default is a next-release decision.

## First ten minutes

1. **Inspect integrity.** From the repository root, run
   `python scripts/check_final_release.py` and `python scripts/check_review_evidence.py`.
   These check source/results consistency; they do not independently rerun Fall.
   `python scripts/check_tree_offline.py` additionally executes the frozen tree
   and capacity rule on committed synthetic cases using only the standard library.
2. **Complete one fresh task.** Run
   `docker compose -f compose.grader.yml run --rm --build --service-ports review`.
   Use the generated local login. Generate decisions, open EECE 490, then Review.
   Expect **Another section**, with **section 2 / CRN 99002** proposed.
   Preview that section, then approve **section 1 / CRN 99001** and reload.
   Your override must persist, the original proposal must stay visible, shared
   availability must fall **7 → 6**, and official registrations must not change.
   Press Enter in the terminal to verify the stored result.
3. **Challenge the operating assumptions.** With Python 3.12 and
   `web/requirements-reproduction.txt` installed, run
   `python scripts/run_review_checks.py --output .local/my-review-checks`.
   Eight operational scenarios and a real-endpoint recovery/export task must
   pass. Existing output directories are refused. The command needs no browser,
   university account or real student data. It does not replace the interface task.

The **Reviewer task** GitHub Actions workflow runs these checks plus a fresh
browser task in the pinned environment and retains aggregate receipts. Inspect
the run for the submitted commit; a workflow file alone is not a passed run.

Each run also uploads a **`reviewer-browser-evidence`** artifact: eight
screenshots (login, requests, decisions generated, the model's *Another section*
proposal of section 2 / CRN 99002, Agree disabled, section 2 previewed, staff
override to section 1 / CRN 99001 agreed, and the state after reload) plus
`reviewer-task.webm`, a video of the whole task at 350 ms per action. Example:
[run 47412356101](https://github.com/Rudri22/capsis/actions/runs/47412356101) on commit `59ccfb8` passed all checks. Artifacts need
repository access and are kept for 90 days. This is CI completing the task,
not the reviewer; it shows what the reviewer's own run should look like.

## Expected comparison and strongest claim

| Same 188-request Fall replay | Supported / confirmed | Unresolved | Occupancy gap |
|---|---:|---:|---:|
| Current ten-input tree + allocator | 158 | 30 | 28.68 pp |
| Requested-only rule | 133 | 55 | 29.19 pp |
| Stronger standalone capacity policy | 160 | 28 | 24.73 pp |

CAP-SIS has **25 more supported outcomes** than requested-only handling; the
paired student-cluster access difference is **13.30 pp [8.29, 18.91]**. The stronger
policy leads on observed access and balance. CAP-SIS preserves more preferences;
the comparisons do not prove ML necessary. Supported outcomes include eight
existing-registration confirmations, and all final decisions remain staff work.

[Full comparison](results/baselines/Comparison.txt) ·
[Design decision and its preference cost](INPUT_SET_DECISION.md) ·
[Measured failure follow-up](../docs/criterion7-failure-analysis.txt)

## Verify the recurring problem

An audit of eight original department form workbooks found source responses in
four registration periods. It deduplicates worksheet copies by source form ID;
these counts are not the cleaned model cohort. The aggregate
[source audit](results/problem-source-audit.json) preserves file hashes and a
redacted EECE 490 source-case check. No student IDs or response rows are published.
To repeat it on the authorized original archive:

```text
python scripts/audit_problem_archive.py --archive PRIVATE_DEPARTMENT_ARCHIVE.zip --output NEW_SOURCE_AUDIT.json
```

The department reports that turnaround can take several days to weeks.
This estimate comes from staff feedback.
The approximately 16-second benchmark covers recommendation generation from ready
inputs. Neither establishes a measured change in active staff handling time.

## Independently rerun the headline result

With the authorized private core packet, from a clean source checkout:

```text
python scripts/reproduce_comparison.py --bundle PRIVATE_PACKET/core --output NEW_PRIVATE_REVIEW_RUN
```

The unchanged core reproducer verifies input/runtime hashes, creates a new pinned
environment and database, and checks the selected-system summary, section
distributions and timetable audit. The wrapper additionally recomputes **both
operational rules** on the same facts and checks their recorded summaries and
safety audits. Integer counts must match exactly; float tolerance is absolute
1e-8. A mismatch is a failure, with logs preserved. This does not refit the
forest/boosting study. No private packet is silently downloaded or committed.

If the packet is unavailable, historical reproduction stays open. A synthetic
case or matching hashes do not count as reproducing the historical comparison.
[Packet specification and full route](../docs/reviewer-reproduction.txt)

The training/Fall tables and competition features were recovered locally and
verified against the published private-input manifest. A fresh team
[predictor-level refit](results/independent-predictor-check.json) matched all
26 recorded category-agreement counts. It was run by the team, not by an
external reviewer; "independent" in the receipt means a separate refit from
checksum-verified inputs. It uses the published source CSV of
ten model inputs and records its actual compatibility environment. It does
not substitute for the full placement replay. The reproducible command is:

```text
python scripts/reproduce_predictors.py --baseline PRIVATE_BASELINE_FOLDER --model-inputs PRIVATE_MODEL_INPUTS.csv --output NEW_PRIVATE_PREDICTOR_RUN
```

## Limits that affect the recommendation

Fall was inspected during system development. Starting occupancy is reconstructed,
and staff may have used academic evidence unavailable in this replay. There is
no untouched final-system test or guarantee of future benefit. Academic eligibility
and uncertain evidence require staff review. The current fresh synthetic task
uses the walkthrough activation; general new-semester inference is not established.

[Verification status](VERIFICATION_STATUS.md) · [Team contributions](TEAM_CONTRIBUTIONS.md)

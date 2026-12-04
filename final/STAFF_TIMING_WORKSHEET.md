# Staff review timing worksheet

**Status: protocol only. No timed staff observations are recorded here.**

Measure how long an EECE staff member actively spends reaching and recording a review decision. The existing [generation benchmark](results/recommendation-timing.json) measures the time until recommendations are available and answers a separate question.

1. Choose six authorized or synthetic cases, in three pairs of similar difficulty. Include a straightforward request, a timetable conflict with a feasible alternative, and a case with shared or missing room evidence. Use the same types of decision-time evidence for both workflows. Give each case a neutral label.
2. Have the reviewer use the usual workflow for one case in each pair and CAP-SIS for the other. Alternate the order of the workflows or reverse the order for a second reviewer. Use distinct cases so the reviewer cannot recall the answer from the first pass.
3. Start the timer when the reviewer opens the request and its prepared evidence. Stop when they record a section, decline the request, or record why it needs more evidence. Pause for interruptions. Record waiting for missing information separately. Use a walkthrough database for CAP-SIS to keep the exercise separate from official registration.
4. Have a staff member check both outputs against the expected timetable, room evidence, and eligibility requirements. Count a faster decision as useful only if the relevant checks still pass. Keep only neutral case IDs and aggregate results in the submission.

| Case pair | Workflow | Active seconds | Waiting or interrupted | Decision recorded | Missed constraint or correction |
|---|---|---:|---|---|---|
| Straightforward | Usual | | | | |
| Straightforward | CAP-SIS | | | | |
| Timetable conflict | Usual | | | | |
| Timetable conflict | CAP-SIS | | | | |
| Shared or missing room evidence | Usual | | | | |
| Shared or missing room evidence | CAP-SIS | | | | |

Report reviewer count, completion count, median and range of active seconds per workflow, and decision-quality checks. Describe the result as a small staff exercise and avoid projecting savings to a full semester without a larger follow-up.

# Other data — last and final system

This file documents how the data in this folder is intended to be used.

## Files

- `34 input clean data.csv`: the approved preserved original reference, containing 930 training requests, the 34 predictors, request/semester metadata and the recorded decision label.
- `training data time tables.csv`: one row for each of those 930 training requests. These are partial reconstructions from later schedules with identified granted sections removed; they are not independently verified request-time snapshots.
- `testing data timetables.csv`: 189 Fall test requests matched to the supplied request-time timetable. One request has no matched timetable; some listed courses have no usable meeting time.
- `real department data.zip`: department workbook bundle containing 22 uploaded Excel workbooks, organized by semester. The ZIP includes a SHA-256 manifest; original workbooks and sheets are preserved.

## Cohorts

The training set has 930 requests from 470 students in the first three semesters. The Fall test set has 189 requests from 146 students. A student may appear in more than one semester. The other 51 requests in the Fall archive are outside the selected decision-matching test.

## Agreed experimental rules

- Disable prerequisite checking for the present experiment; a skipped check is not proof of eligibility.
- Keep semester-specific section limits and physical room capacities separate. Propose increases for staff approval rather than treating room size as automatic authorization.
- Report timetable clashes as warnings and lower priority when a clash is known.
- Prioritize Spring E4 requests at the priority stage of the selected joint optimizer. Same-priority competition is for staff review.
- Treat the 21 training requests of 20 E1 students with no source timetable as assumed clash-free for the agreed experiment. This is an assumption, not a verified empty timetable.
- Preserve both 34-input and 11-input model versions for comparison. The actual tree-plus-allocator evaluation on the 189 requests remains outstanding.

## Scope

This folder is a data reference. The 11-input retrained model and the new integrated precheck/tree/PR #53 allocator prototype have not yet been committed as a completed system. The source workbooks and their semester labels must be checked before building allocations; do not equate final enrollment with verified request-time occupancy.

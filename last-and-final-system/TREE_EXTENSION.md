# The allocator extends the tree

Karen clarified the intended architecture and answered both boundary questions:
any-section permission makes a request a joker regardless of the tree category,
and requested-section recommendations reserve their seats before alternatives
and jokers receive the remaining seats. This supersedes the former global
category-fallback policy. Rudy PR 68 remains unmerged and is not identical to
this clarified policy.

## Routing

| Request | Processing | Section allocator input? |
| --- | --- | --- |
| Explicitly accepts any section | Joker, regardless of the original tree category | Yes |
| Another-section prediction, not a joker | Choose only another checked section | Yes |
| Requested-section prediction, not a joker | Check the fixed CRN and reserve accepted seats first | No |
| Rejection prediction, not a joker | Staff review | No |
| New-section prediction, not a joker | Staff review and section planning | No |

The current frozen 188-request cohort routes as 101 regular requested-section
decisions, 72 alternatives, one joker, 11 rejection reviews and three new-section
reviews. Exactly 73 request rows reach the section allocator. An explicit
“all sec” request is a joker even when the original tree category is requested
section. Blank or multiple particular CRNs are not
silently turned into jokers.

## Fixed recommendations and remaining capacity

`tree_routes.py` assigns the paths without changing any model prediction.
`tree_extension.py` validates fixed requested CRNs and their seat competition
first, then passes only alternatives and jokers to `joint_stage.propose`.
The fixed stage reuses the pinned resource engine to validate compatible fixed
recommendations and apply priorities, without choosing an alternative CRN.
Explicit staff CRN overrides are separate fixed decisions, with their own counts.

Every required section and shared-room resource is reserved. Exact section
allowances are spent once. Unresolved requested-seat ties retain conservative
capacity holds until staff decide. Outgoing switch seats are never released
automatically. Another-section and joker proposals are checked against the
fixed suggestions for overlaps and unknown timing. A fixed request affected by
several new overlaps counts once in advisory clash priority.

Priority and optimization evidence is reported per stage. A sequential optimum
does not claim the all-request maximum of the former global routing policy.
The historical expansion scenario keeps fixed requested recommendations intact
and evaluates only the remaining allocator pool; it is not extra-seat approval.

## Reports and verification

The selected run exports `tree_extension_11.json`, route/proposal-origin columns
in the existing results CSV, stage counts, and the existing capacity/timetable
audits. Every one of the 188 requests appears in the routing report, including
the categories excluded from allocation. Request rows and fitted artifacts
remain in ignored local output.

The observed full replay gives 76 fixed requested-section suggestions, 57
alternative-section suggestions and one joker placement: 134 suggestions in
total, with 54 requests without suggestions. Two suggested requests also carry
a combined timetable overlap review flag under the advisory policy. These
counts are distinct from the 73 section-allocator inputs.

System tests exercise joker overrides for all categories, allocator input
isolation, requested reservations before a higher-priority joker, exact allowance
accounting, unresolved tie holds, fixed/new timetable interactions and unknown
evidence. No student is registered or rejected automatically. Nothing is pushed
without Karen's instruction.

Earlier joint-policy comparisons and the PR 68 55-request review sheet remain
historical evidence for those implementations, not the current extension flow.
The historical ablation driver requires `--legacy-joint` explicitly so it cannot
silently evaluate the old policy as the current selected system.

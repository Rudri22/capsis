# Released tree to section proposals

The released 34-input tree predicts a request-level category; it does not
predict an individual section. This adapter combines that exact released tree
with the shared allocator. It proposes specific CRNs for feasible existing
sections and holds unconfirmed new-section requests for staff review. Plans
are proposals, not actual registrations.

## Synthetic demonstrations

From the repository root, install `model/requirements.txt` and run:

```sh
python model/scripts/allocate_released_tree.py \
  model/examples/tree_section_allocation_synthetic.json /tmp/capsis-tree-allocation.json
python model/scripts/allocate_released_tree.py --compare \
  model/examples/tree_section_allocation_synthetic.json /tmp/capsis-compare.json
python model/scripts/allocate_released_tree.py \
  model/examples/tree_new_section_pending_synthetic.json /tmp/capsis-pending-opening.json
```

Each output path must be new. These examples contain no real student records.
The first predicts another section and proposes CRN `10002`; the last reports a
pending new-section request. The input and released-tree SHA-256 hashes are
written to the result. Use a private location for real request-level results.

## Input contract and behavior

The JSON contains `feature_rows` and a `snapshot`. Provide one feature row for
every `(student, course)` in the explicit `request_roster`, including all 34
prepared feature columns. Use pseudonymous identifiers. Duplicate or unmatched
rows are rejected. Each roster row needs `preference_type`: `specific`,
`any_section`, or `unknown`. For `specific`, supply the positive string
`requested_crn`; otherwise set `requested_crn` to null. The adapter derives
whether an option matches that CRN and rejects a conflicting candidate
`requested` flag. Any-section and unknown preferences remain distinct and are
not counted as exact CRN matches.

When a request, feature, section, candidate, or department-reference row has a
`term_code`, it must match the snapshot's `term_code`. Untagged rows remain
supported, so callers must still verify that all source data belongs to the
semester being compared.

The snapshot uses `capsis_model.allocation_plan.solve_snapshot`: supply the
complete section inventory, candidate options, conflicts, budgets, and
eligibility and timetable evidence. Existing section resource IDs are their
positive CRNs. An `opening` option is excluded from allocation and reported for
staff review, without a CRN or allocated seat. Synthetic and verified
request-time evidence are accepted by default. Reconstructed data requires
`evidence_status: reconstructed` and the explicit `--retrospective` flag. It is
reported as reconstructed, not verified; the adapter checks assertions but
cannot independently certify them.

For explicitly opted-in reconstructed snapshots only, candidates may use
`eligibility_assessed_in_reconstruction: true` and
`timetable_assessed_in_reconstruction: true` instead of the respective verified
flags. These assertions describe a retrospective assessment, not verified
eligibility or a request-time timetable. An explicitly false verified flag is
not overridden. All other evidence and allocation requirements still apply.
Document the underlying assumptions in the evidence reference and do not use
the results for live registration decisions.

All feasible options remain eligible, so the tree's category cannot block
course access. The opt-in tree-category objective follows the access and
applicable balance stages. The solver can override it to preserve those
priorities. Existing-seat retention remains eligible. Tree denial predictions
go to human review and cannot create a new placement or remove an existing
seat. No live API or registration system is modified.

The binary tree-category preference does not overwrite the caller's independent
candidate `value`. A proposal can differ from the tree category; inspect
`matches_tree_category`. That field is null for existing-section proposals when
the exact preference is unknown or any section is acceptable.

## Staff review for a new section

1. A tree recommendation of `new section` appears in
   `pending_new_section_requests` and a course-level `pending_new_sections`
   summary until an approved new section is proposed. Within that demand, the
   summary separates `requests_pending` (no proposed seat) from
   `requests_with_existing_section_proposal`; a student with a retained seat
   belongs to the latter group. These are demand signals, not registrations. A
   preliminary timetable assertion is not needed to report an unconfirmed
   opening.
2. Staff check professor availability, choose days and time, verify room and
   capacity, approve the section, and obtain its CRN. Authorization and budget
   must be settled by staff outside this adapter.
3. Provide the approved CRN as a real non-`opening` section resource. Supply an
   `approved_new_sections` record with `crn`, `course`, `staff_approved: true`,
   `instructor`, `days`, `start_time`, `end_time`, `room`, integer `capacity`,
   and `approval_reference`. Times use 24-hour `HH:MM`; capacity must match the
   resource.
4. Re-run with eligible candidates and verified student timetable and
   eligibility facts. A selected CRN is `proposed_for_staff_review`, not a
   registration. If no approved option is feasible, it remains in review.

Pending openings do not count as allocated seats. The adapter checks required
confirmations but cannot independently verify staff availability or approvals.

## Course-by-course comparison

`--compare` runs three strategies using the **same snapshot**, candidates and
hard constraints. Its snapshot must include one semester `term_code`:

* `tree_assisted` uses the tree denial review gate and category preference.
* `allocator_baseline` uses the same tree denial gate but no category preference.
  Comparing this with `tree_assisted` isolates the category preference.
* `allocator_only` calls no tree and uses neither its denial gate nor its
  preference. Comparing this with `tree_assisted` evaluates the combined tree
  policy. Caller-supplied candidate values must themselves be tree-independent
  for a genuinely independent baseline.

Each per-course result reports request denominators, proposed course access,
exact requested-CRN matches and final section fills. Check solver optimality and
evidence before interpreting a difference. These are simulated plans, not actual
registrations. The existing `allocator_baseline` key is the gated comparison,
not the fully independent `allocator_only` result.

An optional top-level `department_observed` object supplies a historical
reference: `source`, a roster-covering `outcomes` list with `student`, `course`,
`status` (`placed`, `not_placed`, or `unknown`) and `section_crn` (null unless
placed), and a `final_enrollment` map covering the same existing section IDs.
The adapter reports recorded course access, exact requested-CRN matches, and
final section fill rates separately. An unknown outcome remains unknown; missing
final counts may be null. The supplied source is not independently verified and
historical capacity anomalies are flagged, not silently corrected. If no
department data is supplied, the reference is explicitly `not_supplied`.

Compare by **course and semester** using the same requests, offered sections,
starting occupancy, timetables, capacities and policies. Record observed versus
reconstructed starting data; starting and final section enrollments and fill
rates; requested CRNs, department placements and model proposals; students with
course access, exact requested and alternative placements, new-section
proposals and unresolved requests; constraint violations, staff workload and
denominators. Compare with the department as well as the matched allocator
baseline. Keep fitted-release results separate from out-of-fold development
predictions. A training replay is not an unbiased estimate of future impact.



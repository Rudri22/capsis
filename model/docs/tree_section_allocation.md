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

The snapshot uses `capsis_model.allocation_plan.solve_snapshot`: supply the
complete section inventory, candidate options, conflicts, budgets, and
eligibility and timetable evidence. Existing section resource IDs are their
positive CRNs. An `opening` option is excluded from allocation and reported for
staff review, without a CRN or allocated seat. Synthetic and verified
request-time evidence are accepted by default. Reconstructed data requires
`evidence_status: reconstructed` and the explicit `--retrospective` flag. It is
reported as reconstructed, not verified; the adapter checks assertions but
cannot independently certify them.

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
   summary until an approved new section is proposed. These are demand signals,
   not assigned seats. A preliminary timetable assertion is not needed to report
   an unconfirmed opening.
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

`--compare` runs both strategies on the **same snapshot**, candidates,
constraints and tree-denial human-review gate, changing only the category
preference stage. Its snapshot must include one semester `term_code`. The
baseline is therefore conditional on the shared denial
gate, not fully tree-independent. Each per-course result reports request
denominators, proposed course access, exact requested-CRN matches and final
section fills. Check solver optimality and evidence before interpreting a
difference. These are simulated plans, not actual registrations.

Compare by **course and semester** using the same requests, offered sections,
starting occupancy, timetables, capacities and policies. Record observed versus
reconstructed starting data; starting and final section enrollments and fill
rates; requested CRNs, department placements and model proposals; students with
course access, exact requested and alternative placements, new-section
proposals and unresolved requests; constraint violations, staff workload and
denominators. Compare with the department as well as the matched allocator
baseline. Keep fitted-release results separate from out-of-fold development
predictions. A training replay is not an unbiased estimate of future impact.


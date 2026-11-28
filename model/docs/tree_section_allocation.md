# Released tree to section proposals

The released 34-input tree predicts a request-level category; it does not
predict an individual section. This adapter combines that exact released tree
with the existing shared allocation solver. It emits proposed CRNs for eligible
existing-section candidates and holds requests for unconfirmed new sections in
staff review. All placements are proposals, not actual registrations.

## Synthetic demonstration

From the repository root, install `model/requirements.txt` and run:

```sh
python model/scripts/allocate_released_tree.py \
  model/examples/tree_section_allocation_synthetic.json /tmp/capsis-tree-allocation.json
```

The output path must not exist. This example contains no real student records.
It returns `another section` and proposes existing CRN `10002`. To rerun, use a
fresh output path. The input and released-tree SHA-256 hashes are written to the
result; use a private destination for any real request-level results.

To see an unconfirmed new-section request remain pending, use the separate
synthetic example:

```sh
python model/scripts/allocate_released_tree.py \
  model/examples/tree_new_section_pending_synthetic.json /tmp/capsis-pending-opening.json
```

The result contains a pending request and a course-level staff review summary;
it does not report a proposed student placement.

## Input contract and behavior

The JSON contains `feature_rows` and a `snapshot`. `feature_rows` supplies one
row for every `(student, course)` on the explicit `request_roster`, including
all 34 prepared feature columns. Student identifiers must be pseudonymous. A
duplicate or unmatched row is rejected; do not infer a match by row order.

The snapshot uses `capsis_model.allocation_plan.solve_snapshot`: provide the
complete section inventory, resources, candidates, conflicts, budgets and
eligibility/timetable evidence. Existing section resource IDs are their positive
CRNs. An option marked `opening` is excluded from allocation and its request is
reported for staff review, without a CRN or an assigned student seat. The caller
must accurately indicate `requested` for each
candidate. The snapshot adapter accepts synthetic or explicitly verified
request-time evidence; reconstructed historical facts do not become verified
because they are passed to this program. It validates supplied assertions but
does not independently certify their truth.

For each request, only feasible options matching the tree category are eligible.
Existing-seat retention remains eligible even when it differs, to preserve
course access. If the matching choice is unavailable, the case goes to the
allocator's staff review queue; there is no automatic fallback to another
category. Rejection predictions are separately listed for human review and
never remove an existing seat.

## Staff review for a new section

1. A tree recommendation of `new section` appears in
   `pending_new_section_requests` and a course-level `pending_new_sections`
   summary. These are demand signals, not student placements. No preliminary
   timetable verification or invented CRN is required to report pending demand.
2. Staff check whether a professor is available, choose the days and time,
   verify room and capacity, approve the section, and obtain its CRN. New-section
   authorization and budget must be settled by staff outside this adapter.
3. Provide the approved CRN as a real, non-`opening` section resource with
   available seats. Supply an `approved_new_sections` record containing `crn`,
   `course`, `staff_approved: true`, `instructor`, `days`, `start_time`,
   `end_time`, `room`, integer `capacity`, and `approval_reference`. Time values
   use 24-hour `HH:MM`. The capacity must match the section resource.
4. Re-run with an eligible candidate for each student and verified timetable and
   eligibility facts. A feasible selected CRN is emitted as
   `proposed_for_staff_review`; it is not a registration. If no approved option
   is feasible, the request remains pending for staff review.

The adapter checks that required confirmations are supplied and consistent; it
does not independently verify staff availability, approvals, or timetable facts.
Pending opening requests are excluded from the allocator's proposed course
access count. Existing-seat retention is preserved, including while a proposed
new section is awaiting approval.

The category filter is a proposed policy, not proof the tree's decision is
correct. The shared solver retains its configured access, priority, opening,
balance, requested-section and disruption stages. This adapter overwrites
candidate `value` with a bounded category-match score, so it does **not** use a
separate learned option-ranking score. A selected retention can override the
tree category; inspect `matches_tree_category`. No live API or registration
system is modified by this script.

## Planned comparison after the allocator

Compare by **course and semester**, using the same requests, section inventory,
starting occupancy, timetables, capacity and policy for each strategy. Record:

1. Evidence source and whether the starting state is observed or reconstructed.
2. Starting and final section enrollment, capacity and balance; separately
   identify new-section proposals and their authorization and cost.
3. Per-request requested CRN, department placement, model proposal, exact
   requested-section matches, alternative placements in the same course,
   new-section placements, unresolved cases and missing requested CRNs.
4. Course access, requests satisfied, physical and policy violations, balance,
   staff workload and uncertainty with explicit denominators.
5. Results using the fitted release separately from out-of-fold development
   predictions; a training replay is not an unbiased estimate of future impact.

Compare with the department and an allocator-only baseline under the same
inputs. A model classification cannot be counted as an actual requested-section
placement until the CRN, feasibility, and assignment are verified. Historical
replays based on final registrations are retrospective and conditional; this
verified-snapshot adapter intentionally does not accept them as verified facts.


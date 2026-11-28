# Released tree to section proposals

The released 34-input tree predicts a request-level category; it does not
predict an individual section. This adapter combines that exact released tree
with the existing shared allocation solver. It emits proposed CRNs for eligible
existing-section candidates and identifies an authorized new-section proposal
without inventing a CRN. All decisions remain subject to staff review.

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

## Input contract and behavior

The JSON contains `feature_rows` and a `snapshot`. `feature_rows` supplies one
row for every `(student, course)` on the explicit `request_roster`, including
all 34 prepared feature columns. Student identifiers must be pseudonymous. A
duplicate or unmatched row is rejected; do not infer a match by row order.

The snapshot uses `capsis_model.allocation_plan.solve_snapshot`: provide the
complete section inventory, resources, candidates, conflicts, budgets and
eligibility/timetable evidence. Existing section resource IDs are their positive
CRNs; a section proposal marked `opening` is reported separately and has no
invented CRN. The caller must accurately indicate `requested` for each
candidate. The snapshot adapter accepts synthetic or explicitly verified
request-time evidence; reconstructed historical facts do not become verified
because they are passed to this program. It validates supplied assertions but
does not independently certify their truth.

For each request, only feasible options matching the tree category are eligible.
Existing-seat retention remains eligible even when it differs, to preserve
course access. If the matching choice is unavailable, the case goes to the
allocator's staff review queue; there is no automatic fallback to another
category. Rejection predictions are separately listed for human review and
never remove an existing seat. New-section options require an explicitly
authorized opening and the solver's capacity and budget constraints.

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


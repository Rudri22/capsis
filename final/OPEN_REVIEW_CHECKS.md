# Open grader checks and evidence to collect

## Staff turnaround

The 188-request reviewer fixture has 173 recorded submission timestamps. The paired departmental outcome file contains outcomes and CRNs without decision timestamps. The source request workbooks have submission and last-modified fields. Registration and unused-override exports have event timestamps, which do not establish when a final decision was made or communicated. A matched elapsed-turnaround distribution could not be verified from these records.

Use a department-verified extract with one row per request and the fields `request_id`, `received_at`, and `decided_at` in ISO 8601 with UTC offsets. Leave genuinely missing values blank. Run the command on the private file and share only the aggregate report.

```text
python scripts/audit_staff_turnaround.py PRIVATE/decision-log.csv PRIVATE/turnaround-summary.json
```

The output reports coverage, invalid chronology, median, range, and counts above one, three and seven days. For active staff time, use the [observation worksheet](STAFF_TIMING_WORKSHEET.md).

## Snapshot age and decision-time validity

On 4 December, the team relayed the department's confirmation that the Fall
source data came directly from its real-time exports. That establishes the
reported source of the records. The replay still uses reconstructed starting
occupancy, and a capture log linking each original export to its decision cutoff
is unavailable in the submitted evidence.

The authorized replay fixture contains one Fall RESIS snapshot. The reconstructed occupancy and archived exports cannot establish how quickly proposals become stale. A proposed age threshold needs matched historical snapshots and direct evidence of the approved operating constraint.

The filtered registration export has 7,059 rows with enrollment-add,
section-add and registration-status dates. It supplies a recorded status and
its date per row, including some withdrawals and drops. We found no complete,
ordered event history covering earlier status transitions, section changes and
registrations absent from the filtered export. Reversing the latest status
would require assumptions about those missing events. A separate unused-override
export also cannot establish previous enrollment. Use verified snapshots or a
complete event ledger before reporting a historical staleness rate.

For each available age cohort, run the frozen system using the earlier snapshot. Recheck its unchanged proposals on the decision-time export using current timetable, verified physical capacity, shared rooms and enrollment. Report proposals still feasible, dropped for capacity or timetable changes, and lacking enough new evidence. Keep the baseline from the actual decision-time export and use the same eligible requests in each comparison. Report bytes or hashes, capture times and exclusions. Use the observed drift to decide whether an age trigger is justified. Until that evidence exists, recheck feasibility with the refreshed snapshot before approving placements.

## Independent grader checks

Run the [synthetic interface task](GRADER_GUIDE.md#one-representative-interface-task) and retain the terminal receipt. For the [historical replay](../docs/reviewer-reproduction.txt), obtain the authorized pseudonymized packet from the team and confirm the grader can access it as well as the private repository. The local staff and historical checks remain separate from the grader's own receipts.

A fresh local run against the merged handoff source matched the expected Fall
summary, every section distribution and the timetable audit. The raw packet
requires authorized access and stays outside Git.

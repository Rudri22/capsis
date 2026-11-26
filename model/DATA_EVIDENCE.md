# Request-time evidence cleanup

For training, use [LEAKAGE_GUARDS.md](LEAKAGE_GUARDS.md). The audit does not turn
historical reconstruction features into verified prediction-time inputs. The
default training CLI now selects the guarded form-only profile.

This follow-up to PR #55 audits the real local exports and corrects schedule
unknowns. It preserves source CSVs and departmental outcome labels. The audit
creates private evidence tables; it does not certify allocations or fill gaps
with invented approvals, capacities, budgets or registrations.

## Implemented corrections

- Removing every granted section from a final schedule does not prove the student
  held no courses when requesting. Empty schedules count as known only with
  explicit complete/verified, dated evidence before every relevant request. One
  request's verification cannot propagate to another request by that student.
- Clash derivation requires usable timing for every observed mandatory meeting
  of the candidate and retained courses. Missing rows, malformed days/times and
  orphan meeting records remain unknown (`NaN`). Graph features already preserve
  that unknown status. A verified asynchronous meeting may have no fixed time;
  blank/TBA/online descriptions alone cannot establish asynchronous mode.
- With `--resis`, both model input builders now combine the clean and Resis
  meeting inventories. A fuller source adds mandatory labs/recitations; unknown
  components cannot disappear through filtering. Incompatible timing sets are
  flagged for reconciliation rather than picking a source or assuming both
  alternative schedules apply. Held courses also use the fuller observed meeting
  list when consistent with their copied meetings.
- Zero overlap in a reconstruction means **no observed conflict under that
  assumption**. It is not verified timetable feasibility. The separate evidence
  tables make that distinction explicit.
- The inventory audit includes the union of section observations from both
  sources, including sections without candidate rows. This is not proof that
  every observed section was offered at each request timestamp. Public limits,
  physical room limits and approved fixed balancing targets remain distinct.
- A petition-submission flag remains separate from approved-exception evidence.
  `already_registered`, `not_placed`, unresolved, duplicate and withdrawn labels
  are preserved. Possible holdings are flagged for review; they are not silently
  converted into confirmed transfers or new course grants. `section_from` is
  label provenance, not the student's previous CRN.

## Reproduce the private audit

From `model/` with the local inputs available:

```powershell
python -m capsis_model audit-data --clean data/clean --schedules data/request_time --resis data/resis --out outputs/request_evidence/new_run
```

The command requires a fresh output directory outside the source directories and
records input hashes before/after. It rejects duplicate or inconsistent request
identities before joining sources. It writes:

- `request_evidence.csv`: private request identities, observed labels, possible
  course holdings, schedule provenance, submission/approval distinctions and gaps.
- `section_inventory.csv`: every observed section, both sources' public/room
  limits, missing meeting observations and unknown request-time resource facts.
- `option_evidence.csv`: original and reconstructed clash values and evidence
  status for every option. NEW rows remain advisory without concrete timing.
- Aggregate `evidence_summary.json`, `report.md` and a manifest with input/output
  hashes, source row counts, source-code hashes and versions.

`model/outputs/` is ignored by Git. Request/option CSVs and private identifiers
must stay local. Only aggregate findings and hash manifests belong in the PR.
The audited source hashes remained unchanged. The report under
`reports/request_evidence_20261119/` records the audited source version.

## What needs departmental evidence next

Resolve source-version disagreements in public limits and timetables, and obtain
dated registrations/ADD-DROP history, approved exception records and applicable
restrictions, complete mandatory meeting and physical/shared-room facts, starting
enrollments, fixed approved balancing targets, course-level expansion budgets and
authorized concrete section proposals. Earlier Resis extra seats are historical
usage, not approved budgets. Existing historical feature normalization can use
Resis public limits without establishing a verified request-time balancing target.

These inputs support the next adapter for existing holdings/transfers and concrete
allocations. This change does not automatically feed historical audit tables into
the strict fact-snapshot allocator, whose evidence contract remains in force.

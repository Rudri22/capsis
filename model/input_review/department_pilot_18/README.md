# The 18 requests for department labeling

Karen explicitly requested sharing this exact packet with Rudy in private PR 59
on 21 November 2026. It copies the already-selected Fall 2025-26 pilot cases;
no resampling, answer generation or model training was performed.

## Files for Rudy

- reviewer_A.csv: your 18-case review form. All answers are initially blank.
- case_lookup.csv: case-to-request/student identifiers already used by the project,
  plus semester and course. Use the existing authorized identity mapping and
  department archives to retrieve the correct student's records.
- independent_cutoff_template.csv: the same 18 identities with blank cutoff dates,
  archive references and verifier fields. No historical dates have been guessed.
- INSTRUCTIONS.md: labeling criteria and structured support fields.
- reviewer_B.csv: the same cases for a different independent reviewer. Keep this
  review separate; the second reviewer should not see your completed answers.
- packet_manifest.json: hashes identifying the files handed over before labeling.

No original department actions, target uncertainty flags, model predictions,
sampling buckets or outcome-bearing coordinator key are included. The student
identifier is the existing project key, not a newly reconstructed identity.
This packet does not include the actual historical degree/advising archives.

## Complete the historical context before known answers

First establish the actual archived request/batch cutoff for each case and the
student's remaining requirements, planned graduation and feasible alternatives.
Confirm source availability, the applicable degree plan and timeline. A current
recollection, catalogue role or E4 standing alone does not establish feature 36.

Complete the independent cutoff file separately as independent_cutoffs_verified.csv,
record its SHA-256 before
labeling, and notify Karen/the coordinator. The staff cutoff context and local
sealed coordinator packet must be rebound to those verified cutoffs before
known answers are admitted by the comparison. Use the same fixed cases; do not
sample again to find easier ones. Unestablished cutoffs/facts remain unknown.

Then complete reviewer_A.csv using 1 / 0 / blank and the supporting fields from
INSTRUCTIONS.md. Different sections of the same course in the same term do not
by themselves remove the need for the course. An elective supporting a personal
focus area may deserve preference without being graduation-critical.

Keep these original blank files intact; return reviewer_A_completed.csv (and
reviewer_B_completed.csv from the second reviewer) containing only these same
18 cases and their supporting archive references. These exact return paths and
independent_cutoffs_verified.csv are allowlisted for the private handoff; other
datasets and raw archives stay excluded. Record whether you have already
seen each case's historical outcome. Such a review can provide evidence, but
outcome-exposed cases cannot be presented as blind agreement. A second reviewer
needs their own independent file and honest exposure declaration.

The coordinator will verify evidence, address disagreements/unsupported claims,
and report coverage before deciding whether to extend labeling or compare models.
No consensus or raw matching answers are automatically converted to training labels.
See ../PILOT_PROTOCOL.md and ../FEATURE_36_PROPOSAL.md for the full workflow.

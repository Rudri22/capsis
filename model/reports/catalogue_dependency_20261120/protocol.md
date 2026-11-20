# One bounded catalogue-dependency comparison, fixed before fitting

Primary comparison: original 34 predictors versus those same 34 plus one
`catalogue_listed_prerequisite_for_required_course` input. Reuse the exact 930
development requests, 470 students, original targets and frozen baseline feature values
from the completed checklist study. The four sparse student-claim columns are excluded
from all profiles in this study, allowing the new relationship's effect to be isolated.

The new field means the requested course appears in the available parsed prerequisite
expression of a required course in this major. An OR alternative may exist. It is not
verified individual progression need, completed prerequisites, repeat necessity or
graduation status. Zero means no reference in the available parsed source, not proof
that no other course depends on it. The 2025-26 catalogue is used for 202610/202620
only; 202520, unknown majors and missing course rules remain unknown. Catalogue
publication timing and applicability to each student's admitted cohort remain uncertified.

Predeclared diagnostic: original 34 plus a single catalogue-availability indicator,
one where the relationship is recorded and zero where it is unknown. This checks whether
apparent gains are explainable by catalogue coverage/semester rather than the relationship.
It does not certify that missingness has no effect.

Use the existing bounded protocol without new settings: seed 0, 5 outer student-grouped
folds, 5 inner student-grouped folds selecting depth 2/3/4/5 by accuracy with smaller-depth
ties, minimum leaf 5, no weighting and new-section threshold .70. Encode categories and
select usable extra columns inside each training partition, including the inner folds.
Fixed 500-tree forest and 300-iteration boosting references use their existing settings.
No profile includes labels, reasons, student IDs or unverified approval/graduation flags.

Evaluate 202610 and 202620 separately using only earlier terms, purging returning evaluation
students from training. Primary diagnostics: accuracy, balanced accuracy, macro F1,
unflagged accuracy, class precision/recall, confusion matrices, majority floor and paired
student bootstrap intervals for fixed out-of-fold predictions. Report all profiles and
both chronological checks; no profile promotion based on one favorable metric.

202710 was already inspected and remains excluded from fitting, tuning and scoring. No
live 202720 responses, raw labels, data sources, deployment or allocation policy changes.
This is retrospective development research: inherited schedule/capacity timing remains
uncertified. Better agreement with department labels is not proof of better allocations.

Commit implementation and this protocol before fitting. Freeze source, code, catalogue,
prepared-table and original-run hashes; abort on changes. Save exact folds, probabilities
and fitted fold models. Match the source audit's candidate values before fitting. Do not
rerun seeds, thresholds or depth grids in response to these results. Additional studies
require a new rationale and a separate recorded protocol.

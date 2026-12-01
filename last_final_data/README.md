# CAP-SIS organized data

This folder retains the existing source files in their existing locations so
the system and data-fingerprint checks continue to use the same inputs. No
dataset was moved or rewritten during the repository organization.

| File | Purpose |
| --- | --- |
| `34 input clean data.csv` | Approved 930-request training set used by the 34-input and selected 10-input trees. |
| `training data time tables.csv` | Organized training timetable evidence. Missing entries remain unknown. |
| `testing data timetables.csv` | Organized timetables for the selected 188 Fall requests. |
| `allocator data.csv` / `allocator data.xlsx` | Historical section enrollment, published capacities and section-specific evidence. |
| `real department data.zip` | Existing department source workbooks. |
| `selected model inputs.xlsx` | Just the 10 inputs the selected model uses (7 base + 3 competition), with their definitions and the values for the 930 training and 188 Fall requests. |
| `fall decision explanations.xlsx` | A plain-English reason for each of the 188 Fall requests: what the student asked for, the model's recommendation, what the system did, and why the model decided it. The reasons are the decision tree's actual decision path, written for staff without symbols or thresholds. |
| `other data/` | Supporting tables, archive, corrections and related evidence. |
| `spring 202720 test/` | Spring 2026-2027 EECE requests prepared as the model's 10 inputs, for a prospective test on an unseen term (no final decisions yet). See its own README. |

Karen confirmed with staff on 30 November 2026 that the supplied data is
available at request time. That confirmation does not fill missing fields or
resolve the two ambiguous training identities. The existing 930 training and
188 Fall request scopes and approved policies remain unchanged.

This is a private repository. Generated models, intermediate checks and
student-level evaluation results are saved to ignored `local-output/`.
Aggregate comparisons for model selection are in [experiments](../experiments/README.md).

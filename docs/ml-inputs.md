# Student form and ML input handoff

## Review the student form

[Open the student Google Form for Spring 2026–2027 (202720)](https://docs.google.com/forms/d/e/1FAIpQLSfeT2NZvDzOpL5apFoyfwe0y6HZag8wBCvzryL2uP-YY_Fr1w/viewform).
The form lives on Google and uses Google's verified-email sign-in. It remains
available when a developer's local CAP-SIS server is stopped. Students submit
identity, course request and supporting details, not their timetable.

Staff manage saved questions, course choices, collection status and response
copying from CAP-SIS. See [Google Forms setup](google-forms.md). The repository
contains no department OAuth tokens or student response files. Another checkout
needs an authorized Google connection to manage a form; cloning the code does
not grant control of the linked department form.

## Department input sequence

1. Sync the selected semester through the RESIS extension. EECE courses populate
   capacity requests; the full catalog resolves student registrations across
   every department.
2. Collect requests in Google Forms. CAP-SIS preserves copies and validates them.
3. Close collection and upload the department registration Excel. Match student
   IDs and resolve each CRN against the same semester's RESIS catalog. CRNs are
   reused between semesters, so matching by CRN alone is invalid.
4. View timetables on the website or download the original schedule Excel layout.
5. Supply department course seat budgets, public registration limits, enrollment,
   physical/shared-room limits and eligibility evidence before generation.
6. Prepare model inputs and review proposed placements. Historical decisions are
   separate labels, not request-time features.

See the [six-step department workflow](semester-setup.md). Copies waiting for a
department schedule remain preserved; schedule import retries them. Repeated
syncs do not create duplicate canonical student/course requests.

## Student request fields

The saved schema controls wording, enabled questions and choice labels. The
current form uses these internal keys:

| Fields | Purpose |
| --- | --- |
| `student_id`, `major`, `year_level` | Join to registrations; CAP-SIS validates nine ASCII ID digits |
| `course`, `request_purpose`, `error_type` | Course and registration request |
| `current_section`, `requested_section` | Held/preferred section when applicable, validated against the course |
| `repeat_status`, `required_this_term`, `graduation_term` | Supporting details supplied by the student |
| `has_petition` | Whether a related petition has been submitted (Yes/No) |
| `confirmation` | Student confirmation |

Supporting answers are not automatically verified eligibility evidence or
decision labels. Google retains originals; CAP-SIS receives local copies.
Major choices include CCE, ECE, CSE and Other. CSE is retained as CSE when a
request is joined to the department's registration input.

### How the form lines up with the training data

The decision tree learns from the past forms (202520, 202610), so a question is a
model input only if the past forms asked it the same way.

| Question | Past forms | Model |
| --- | --- | --- |
| Major: CCE, ECE, CSE, Other | CCE, ECE, CSE | input |
| Class standing: SO, JR, SR, S4, GR, PH | E1, E2, E3, E4, GR, PhD | input, as the year 1–6 |
| Registration error: capacity, class, prereq, major | same four codes | input |
| Petition | petition number given | input |
| Preferred section | always a section | input (clashes, free seats) |
| Course, submission time | same | input |
| What do you need?, "No registration error" | not asked: every past request had an error | section changes and conflicts go to staff, not the model |
| Repeating?, Required this semester?, When do you expect to graduate? | not asked | collected; inputs once a term or two of answers exists |

- **Class standing** is the standing in the requested semester. Past forms used the
  same convention: "E2 going to E3" counts as E3, so E1→SO, E2→JR, E3→SR, E4→S4.
- **Preferred section** is required by default: the section the student tried to
  register in. "Any suitable section" leaves the section inputs empty.
- **Expected graduation** is relative to the requested semester (this semester, next
  semester, later, not sure), so answers mean the same thing in every term.
- **Schedules** for request-time inputs must be exported when the form closes, before
  staff decide anything; otherwise granted sections leak into the inputs.
- Saved schemas keep their own settings: a form created before these defaults needs
  the same changes in the form editor.

## Exact schedule Excel contract

**Match student schedules → Download training Excel** exports one `Sheet1_Query`
worksheet with 53 columns, in this order:

1. `ID`, `CLASS`, `MAJOR`, `TERM_CODE_KEY`, `CRN_KEY`, `DEPT_CODE`, `SUBJ_CODE`, `CRSE_NUMBER`.
2. For each group `n = 1..5`: `BEGIN_TIMEn`, `END_TIMEn`, `MONDAY_INDn`,
   `TUESDAY_INDn`, `WEDNESDAY_INDn`, `THURSDAY_INDn`, `FRIDAY_INDn`,
   `SATURDAY_INDn`, `SUNDAY_INDn`.

Each row is one student/registered CRN. Times use 24-hour Banner HHMM values
(for example, 1700). Day columns contain their respective `M`, `T`, `W`, `R`,
`F`, `S` or `U` indicator. Unused groups stay blank. Confirmed courses without a
fixed meeting retain their registration row with blank meeting fields. More
than five meeting groups is rejected rather than truncated.

IDs, class and major come from the original department file; meetings come from
its matched RESIS snapshot. Missing department codes stay blank. The download
asks for the original imported file to restore IDs without persisting them in
normalized schedule tables. The separate JSON export uses pseudonyms.

See [schedule validation and export](department-schedules.md),
[`schedule_training.py`](../web/workflow/schedule_training.py) and the existing
[`build_enrollments` reader](../pipeline/capsis_data/build.py). All five meeting
groups and Sunday are supported. This export is an upstream schedule input,
not a trained model or a complete labeled dataset.

## Model preparation and leakage

Course allowances are department-entered budgets shared across a course's
sections. Physical room limits, shared-room constraints, public registration
limits and enrollment are separate constraints. Unused room places do not
automatically authorize an additional-seat course budget.

Use schedules captured **before decisions** for request-time features. Converting
a final enrollment file to this layout does not remove leakage. Historical
decisions and final registrations remain separate label/evidence inputs. Live
requests are pending, not training labels. Retain the existing term splits and
locked test-term policy in the [model data guidance](../model/README.md).
This change does not retrain the model or replace its scorer.

## Verification

- Web: `cd web` then `python -m pytest`.
- Pipeline: `cd pipeline` then `python -m pytest`.
- Form/connector rules: `node --test integrations/tests/*.test.cjs` from the root.
- Complete isolated department scenario:
  [`test_department_workflow_e2e.py`](../web/tests/test_department_workflow_e2e.py).
- Native Google copying, ID matching and duplicate protection:
  [`test_google_forms.py`](../web/tests/test_google_forms.py).

Tests use isolated fixtures and simulated Google transport. They do not submit
student responses or change the live form. Confidential datasets, generated
training workbooks, credentials and local databases are not included in Git.

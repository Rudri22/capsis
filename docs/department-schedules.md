# Department schedule input

Student requests and department registration exports are separate inputs. The student form collects the 9-digit student ID and request details. Students do not construct a timetable. After requests close, the department uploads its registration export in **Semester setup → Department student schedules**.

The upload accepts the university Student Course Detail `.xlsx` export, or UTF-8 CSV. Use one worksheet with headings in the first row. Required columns:

| Column | Meaning |
| --- | --- |
| TERM_CODE | Exact Banner semester code, also used by the synced RESIS catalog |
| ID / Student ID | 9-digit university student identifier, preferably stored as text |
| CRN | Registered section CRN, 5 digits |

Optional `MAJR_CODE1` and `CLAS_CODE` provide the department's major and class standing. With the minimal format, those values come from the student's request. A blank CRN explicitly records no registrations; it cannot be mixed with CRNs for that student. Every included student must have their complete current schedule. Students absent from a partial upload are preserved.

The university export's `REGISTRATION_STATUS_CODE`, `REGISTERED_IND` and `ENROLLED_IND` are used when present. RE/RW registrations are included; dropped and withdrawn statuses are excluded. Unknown statuses require review. Repeated student/CRN rows are counted once. Contradictory profile values, malformed IDs, mixed semesters, unknown CRNs, mismatched course/section labels, and malformed meeting times block confirmation. Courses with no meetings listed remain registered courses: the department can confirm that they have no fixed meeting time (for example, asynchronous online or research courses). This confirmation is recorded with the import and prevents false timetable conflicts; it does not invent meeting times. If a scheduled meeting is expected, correct RESIS and validate again.

The file's term must exactly match the selected CAP-SIS term and its applied RESIS snapshot. CRNs are never matched against another semester. Days and times come exclusively from the matching RESIS section, including its lecture, laboratory and other meetings. All departments are supported for schedule conflicts; only EECE sections enter the capacity-allocation inventory. No non-EECE capacity, enrollment total, or course budget is invented.

Validation is a preview. Confirmation requires closed requests, no existing solution, a department-supplied capture timestamp, and the same RESIS snapshot used in the preview. Repeated confirmation of the same file/snapshot is idempotent. The import replaces each included student's schedule for this term and retains the source-batch and snapshot references. A subsequent RESIS sync makes schedules stale until revalidated. Generation is blocked while requesting students lack schedules or the snapshot has changed.

Student IDs are converted to keyed hashes on the server and never written into the normalized schedule tables or ordinary JSON export. The server's Django secret must remain stable for identity matching. Existing request/student links are preserved; conflicting mappings require staff review. New Google-backed requests can join the department input by student ID without creating login accounts. A verified submission email and an ID match are evidence for request intake, not a university certification or permission to approve a placement automatically.

**Export resolved schedules** returns a JSON input with semester, student pseudonym, capture time, RESIS digest, CRNs, course/section labels, and every meeting's days/start/end in minutes. Confirmed courses with no fixed meeting have `no_fixed_time: true` and an empty meeting list. This is a schedule input for future training or evaluation, not a set of decision labels. It does not change the existing model's training sets or retrain a model. The form's original Google responses and existing outcomes remain intact.

Use schedules captured before department decisions for training features. CAP-SIS records the department's capture timestamp; it cannot infer request-time provenance from registration-add dates or make a final-registration export leakage-free by relabeling it. Keep final outcomes as separate labels. The example supplied in November 2026 is for **202710 (Fall 2026–2027)** and must not be matched to the **202720 (Spring 2026–2027)** RESIS catalog.

## Website display and model input

The website provides a student selector or ID lookup and a weekly timetable. Every registration also appears in the accessible course table, including confirmed courses with no fixed meeting. Overlapping meetings are placed side by side. This view does not alter the training schema.

**Download training Excel** uses the supplied Student schedule template exactly: one `Sheet1_Query` sheet, 53 columns in the same order, one student/CRN per row, and five groups of BEGIN_TIME, END_TIME and Monday–Sunday indicators. Times are 24-hour Banner HHMM values from the imported same-semester RESIS snapshot. Midnight values preserve leading zeroes. Unused groups and confirmed untimed meetings remain blank. More than five meetings causes an explicit error rather than truncation.

Upload the original imported department file again for this download. Its digest and current registrations must match the imported batch and current RESIS snapshot. Raw 9-digit IDs are used in the response so the existing training pipeline can match inputs. The normalized tables and ordinary JSON export remain pseudonymous. Downloads require staff permission and are not cached. DEPT_CODE is preserved when present in the source; unavailable department codes stay blank. The source's class and major codes are retained.

Imports accept TERM_CODE_KEY, CRN_KEY, CLASS, MAJOR and CRSE_NUMBER aliases. Uploaded meeting columns do not replace RESIS as the timing source. Exports contain imported registrations, not solution placements or decision labels. A captured-before-decisions source is still required for request-time provenance; format conversion does not remove registration leakage from a final schedule.

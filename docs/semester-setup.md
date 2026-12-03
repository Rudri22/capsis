# Department semester setup

> Historical setup/design record. The current setup has four steps and no course
> budget or saved-usual-setup control. Use [current workflow](current-workflow.txt).

Create a semester from **Standard templates (editable)** or a saved usual setup. Only form settings, room defaults and course allowances are reused. Courses, registration snapshots, students, requests, decisions and collection dates start fresh.

## Before entering the Dashboard

New semesters open a focused five-step setup: **Sync semester courses → Prepare the student form → Confirm room limits → Set course seat allowances → Finish setup**. Only the active task is shown. Continue becomes available when that task is complete; Back allows corrections. Later tasks cannot be opened before earlier tasks are ready. The creation page asks only for semester and academic year; saved defaults remain available without an extra starting-choice selector. The Dashboard redirects authorized setup staff back here until setup is finished. Staff without setup permission see a setup-in-progress message. Navigation never marks setup complete.

The Finish action checks the saved catalog, current external form definition, course budgets and confirmed limits for named rooms. It does not require student requests or schedules, and does not open collection or generate a solution. Meeting/feasibility checks still run before analysis. Existing semesters retain access; this entry requirement applies to newly created semesters. Completion is stored separately from whether student intake has been published or opened.

The `workflow.0019` migration adds `SemesterSetup.onboarding_complete`. Run migrations after pulling. Existing rows start complete for compatibility; the new-semester creation flow explicitly starts unfinished. Completion is audited.

## After entering the Dashboard

1. **Sync semester courses.** Pair the Chrome extension to this CAP-SIS semester. Select the matching semester in RESIS and sync. EECE courses populate requests; the full catalog resolves registrations from every department.
2. **Prepare the student form.** Edit the standard questions, preview the result, connect Google and send the saved questions/course choices. Changing the saved definition makes this step incomplete until Google is updated.
3. **Collect student requests.** Share the public student link. At the end, close collection and sync responses. Copied responses awaiting schedule matching are preserved for the next step.
4. **Match student schedules.** After collection closes and before assigning seats, export registrations for everyone who submitted a request. Use the same real 9-digit university ID in the student form and in the registration Excel's `ID` column. CAP-SIS links requests automatically and uses this semester's RESIS CRNs to build the timetables. Review any missing matches and confirm courses with no scheduled meeting. The schedule page provides weekly views and the original 53-column model-input Excel export.
5. **Set rooms and seat budgets.** Edit the downloaded templates or save individual course allowances on screen. Budget downloads list synced courses and existing default values; missing allowances stay blank. Room downloads include synced room names, with unknown limits left blank and marked uncertain. Enter explicit zero allowances when no extra seats are authorized.
6. **Review inputs and find a solution.** Check readiness, then continue to the Dashboard. Its existing generation checks remain authoritative. Review proposed placements before issuing offers.

Use **Save as the department’s usual setup** in step 5 to reuse room details, course allowances and form wording. Saving a usual setup does not modify another semester. Templates remain editable; previews validate imports before saving.

The room step includes the department's 53-room inventory from `Rooms 202620.xlsx`.
**Use department room list** previews the defaults and preserves saved capacity edits.
The original department Excel can also be downloaded, edited and uploaded. Its Building,
Room, Room type, Capacity and Notes columns are accepted directly. Room names are matched
to RESIS building labels. ARCH 101's conflicting 35/45 note and IOEC 418's `12?` stay
uncertain until staff confirm them. These values describe physical rooms, independently
of public registration limits and course allowances.

Course allowances are entered once per course and apply across all its sections. The
course table shows filled seats and public limits from RESIS, with missing counts shown
as **Not synced**. An allowance of 5 for EECE 210 is one five-seat course budget, not five
seats per section. CSV templates include semester courses and saved allowances; missing
allowances remain blank for staff to enter explicitly.

Navigation never marks a step complete. Status comes from saved data and existing readiness checks. Staff can revisit any step; existing collection/solution locks still protect edits. Training requires a schedule source captured before decisions; formatting or export does not turn final enrollment into request-time evidence.
# Repeating a local test semester

Do not delete/recreate a semester to replay setup. Use the guarded local reset:

```powershell
python manage.py restart_test_semester --code 202720 --confirm-name "Spring 2026-2027" --actor admin1
```

This first previews the target without changing anything. Add `--apply` only to restart an empty test semester. The command requires `DEBUG=True`, a department administrator, an exact semester name, closed collection, and a verified SQLite backup. It refuses semesters containing requests, proposals, historical imports, roster/schedule imports or saved responses. Connected native Google originals and custom Google ledgers are checked too; an open form, existing originals or an unavailable Google service blocks the reset. Custom ledgers are checked from their first submission row regardless of the saved sync cursor. Empty deployed forms keep their URL, private storage and pairing.

The term ID/code, RESIS pairing, questionnaire, shared records, audit trail and original headroom observations survive. Test catalog, snapshots, room confirmations, seat budgets and setup progress are cleared in one transaction; a subsequent RESIS sync reattaches the source records. A failure rolls the reset back. Google forms/Sheets are never changed or deleted by this command. The current semester is not automatically reset when this code is installed.

The ordinary Create semester page also offers a direct link to an existing semester, rather than requiring another record or a deletion.

For an explicitly disposable local test, `--reset-form --archive-intake --recreate`
also restores the standard questionnaire, clears backed-up local source copies and
test audits, and hides the reserved semester until it is created again. Original
Google responses must already be copied and checked; they remain in Google. The
verified ledger cursor is retained so old originals do not reappear as new responses.
Create semester reuses the reserved term ID and RESIS pairing. Automatic RESIS
refresh is paused while creation is pending, without revoking the connector.

During initial setup the custom form page exposes preparation, preview and the
student link. Open/close and response sync actions require finished setup. After
setup, those controls are under Semester settings → Form connection and responses.

## Collection-first Dashboard

Completed setup moves to **Semester settings**. The Dashboard shows one current
task rather than the full readiness checklist. Set the request period in Beirut
time while preparing the form, or from the Dashboard. A scheduled period shows a
countdown and the shareable student link. Opening, closing and post-close response
copying run without the Dashboard being open. Manual closure pauses automatic
reopening; saving a new period or explicitly reopening resumes collection.

Production must run the existing Celery worker and Beat task
`workflow.tasks.sync_google_forms` (once per minute). The local autoreloading Django
server, with DEBUG and eager Celery enabled, uses a development-only background
clock instead (15-second checks). Neither mode runs when the server is stopped.
Successful post-close copies are checked at most every five minutes; failed or
unfinished copies retry. Google remains the original response store.

After the form closes and the latest responses are copied, the next task is the
department registration Excel. Schedule imports are blocked before this point for
scheduled collection. Matching checks the semester and joins student IDs and CRNs
to the same RESIS snapshot, including other departments. Courses without fixed
meetings need explicit confirmation. The model export retains the original
53-column format, including five meeting groups. Attached example workbooks define
the formats; they are not imported as current-semester data.

Generation still checks all allocation prerequisites server-side. Unmatched
responses, stale schedules, room limits and course allowances can block generation
even though completed setup checks are no longer displayed on the Dashboard.

Schedule preparation uses three separate views: upload registrations, review CRN
matches, then create the model Excel. Confirmed imports move straight to the Excel
step; timetable browsing and file replacement are separate secondary views. The
source upload is kept in the server cache for 30 minutes, under a random token
bound to the staff session, actor and semester. This permits Excel creation without
uploading again. Raw IDs are not added to normalized schedule rows or sessions.
If the cache expires, restarts or is unavailable on another worker, the Excel step
asks for the original imported file again; saved schedules are preserved. Shared
cache configuration is recommended when serving multiple workers.

Connector 0.4.0 reports RESIS-tab availability over its existing semester-scoped
Bearer connection. CAP-SIS polls this server-side status, so it also works from the
built-in preview or another browser. Chrome does not need a separate CAP-SIS login
after pairing. A staff sync request is CSRF-protected; the connector checks for it
every 30 seconds while Chrome runs and sends the usual validated snapshot. The
page shows loading until the snapshot arrives or a connector error is reported.
Revoked connections and inactive/unauthorized owners cannot report presence or
receive sync requests. No token is returned to the CAP-SIS page. Reload the installed
extension once after updating it, then refresh RESIS; routine use needs no re-pairing.

Connector 0.4.1 handles startup/alarm failures, incomplete tab events, malformed
messages and reply ports that close during a sync. Automatic failures update the
popup status without deleting the saved pairing. Reload the installed extension
and refresh RESIS to load updated worker and content scripts. Chrome can retain
historical error entries after an update; clear those before checking for new ones.

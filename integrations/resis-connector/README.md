# CAP-SIS RESIS connector (local Chrome)

This connector is prepared for local testing, not yet installed or paired.

1. Start CAP-SIS at http://127.0.0.1:8000/.
2. In Chrome, open `chrome://extensions`, enable Developer mode, and choose **Load unpacked**.
   Select this directory. Review the permission prompt: it covers resis.org and local
   CAP-SIS only. Installing an extension is a user action; it has not been automated.
3. Refresh your signed-in RESIS tab so the content script loads.
4. In CAP-SIS, select the matching semester, then Semester settings > RESIS connection.
   Generate a pairing code and paste it into the connector popup.
5. Click **Sync now**. Confirm the term, source timestamp and section count in CAP-SIS.

Background checks run every 15 minutes only while Chrome and a signed-in RESIS tab
are available. This does not provide unattended server-only access or bypass RESIS
authentication/protection. If the session expires, sign in directly to RESIS and retry.
No password, RESIS session cookie, or personal saved schedule is copied to CAP-SIS.
All departments’ course counts and meeting information are transferred. EECE courses populate capacity requests; the full catalog populates student schedules. The connector token
is scoped to a single CAP-SIS semester and is revocable from its connection page.

Before any solution exists, validated observations update the timetable and section
counts. Existing solutions and imported history keep observations as review snapshots.
Department course budgets are never inferred/overwritten. RESIS has no verified
physical room/shared-resource limit in this response, so fresh source counts do not
authorize seat allocations: department room headroom still needs review.

Student request menus use only the latest snapshot's sections for the paired
semester. After a successful sync, CAP-SIS also refreshes its connected Google
draft when that form is closed and has no responses. Open forms and forms with
responses keep their existing questionnaire for staff review. Students' declared
schedules remain supporting answers, separate from verified roster records.

## Data contract observed on 7 November 2026

RESIS itself POSTs to `/server/process.php?process=download` with form fields
`type=semester`, `semesterID=<six-digit term>`. Its response includes `semester`
and personal `registered` data. The content script allowlists course fields from
`semester.courses` and drops all personal fields before messaging the background worker.
`seats.reserved` is the displayed enrollment count; `seats.capacity` is the public limit.
The source timestamp and matching semester label are validated by CAP-SIS.

This is an observed website interface, not a documented official API. A source format
change fails validation instead of replacing data with an empty or mismatched snapshot.

## Updating an installed connector

Version 0.3.0 adds **Connect extension** and **Sync semester courses** to the
CAP-SIS RESIS connection page. Reload the updated extension once in Chrome,
then refresh that page. No pairing-code copy/paste is needed for future semesters.
Manual pairing remains available as a fallback.

The new content relay runs only on the local CAP-SIS semester connection page.
Its worker checks the extension ID, exact local origin/path, top-level frame,
allowed actions and semester. Pairing is initiated by an explicit staff click,
uses the existing CSRF-protected authenticated endpoint, and exchanges the
single-use expiring code. The persistent token stays in extension storage and
is never sent back to the webpage. No host permissions were added. RESIS sign-in
and selection of an available semester remain normal user actions in RESIS.

Reload version 0.3.0 in Chrome’s Extensions page, refresh the signed-in RESIS tab,
and click Sync now. Pairing is retained. Older EECE-only snapshots cannot supply
other departments until a full sync arrives. Non-EECE catalog entries remain
schedule choices; they never create department seat budgets or allocation candidates.

# Google Forms intake

The student form lives on Google Forms. CAP-SIS is the staff control interface
and receives copies; it never deletes Google responses. Saving the CAP-SIS editor
alone does not update or publish a Google form.

## Connect the owner once

1. From **Semester setup → Prepare the student form → Connect and update Google form**, select Google Forms if needed.
2. Open **Set up Google connection**. Use the Google account that should own the
   department's forms and a Google Cloud project controlled by the department.
3. Enable the **Google Forms API**. Configure Google Auth Platform, then create
   an OAuth client of type **Web application**. Register the exact callback shown
   by CAP-SIS (locally, `http://127.0.0.1:8000/workflow/google/callback/`). Use the
   same hostname for CAP-SIS sign-in and the registered callback.
4. If the consent app is in Testing, add the owner as a test user. Download the
   client JSON and upload it through CAP-SIS's Google settings page. Alternatively
   set `GOOGLE_FORMS_CLIENT_ID`, `GOOGLE_FORMS_CLIENT_SECRET` and
   `GOOGLE_FORMS_REDIRECT_URI` in the server environment.
5. Choose **Connect Google account** and personally authorize the form owner.
   Signing into the Google Forms website alone does not grant CAP-SIS API access.

OAuth uses a one-time state, a ten-minute expiry and PKCE. Client credentials and
refresh/access tokens are written atomically under
`CAPSIS_PRIVATE_STORAGE/integrations/google-forms/`, separate from public files
and Git. No token is stored in a model or rendered in the staff interface. Back up
this private volume securely; restoring only the application database may require
reconnecting Google. The connection owner must retain active department access.
No Google API credentials are bundled with the repository.

The consent scopes are `forms.body`, `forms.responses.readonly`, `openid` and
`email`. The owner grants access once; student respondents use Google's normal
Forms sign-in, rather than the staff OAuth connection.

## Department workflow

1. Design and save the student questions inside CAP-SIS. All four supported
   registration errors are available. Course/section choices are taken from the
   semester timetable; no student roster is sent to Google.
2. Choose **Create closed Google draft**. The form is kept unpublished and
   closed, collects verified Google email addresses, and includes the saved
   core and additional questions. A draft can be prepared before the timetable;
   placeholder course choices cannot be opened for collection.
3. Add the timetable and choose **Send saved questions to Google**. Question
   replacement is allowed only while closed and before any responses exist or
   have been copied. This preserves response history. Revision checks avoid
   silently overwriting simultaneous Google edits.
4. Choose **Open Google form**, then share the actual Google student link.
   Student submissions are stored by Google even while CAP-SIS is unavailable.
5. **Sync responses now** retrieves local copies. The background process does
   the same automatically. In the department-schedule workflow, students supply
   their 9-digit ID and request details, not a timetable. Responses wait for the
   department registration Excel, then match by student ID within this semester.
   Importing the schedules automatically retries preserved Google responses.
   Older account-roster workflows still support verified email/account links.
6. Close the Google form, sync and review pending copies before finding a
   solution. Generation performs a fresh Google sync/check. Unavailable Google
   access, an open form or unresolved copies blocks generation.

Opening/closing is an explicit Google API action. Planned closing dates are
applied by the background sync process while it is running. Responses outside
the configured collection window are retained for review. The integration does
not claim that a CAP-SIS process can control Google while that process is offline.

When switching from the earlier custom Google-hosted form, close it before
selecting Google Forms. Its original Sheet and copied responses remain intact;
**Earlier submissions** in the controls opens those source records. Only the
selected intake provider is polled for new submissions.

## Automatic copying

Docker Compose includes a scheduler and the existing worker. Both web and worker
share the private storage volume. The scheduler queues synchronization once per
minute. Run only one scheduler per deployment.

For local development without Redis/Celery, run from `web/` using the same
database and private-storage settings as the web server:

```powershell
python manage.py sync_google_forms --watch --interval 60
```

Omit `--watch` for one pass; add `--term <database term ID>` to scope it. The command
reports counts, not student identities or credentials.

Copies are unique by connection, response ID and payload digest. Each distinct
Google response version received during sync gets a separate preserved copy; an existing request is never
silently overwritten. Different response IDs for the same student/course remain
separate source copies but do not create duplicate canonical requests. Network
failure partway through pagination leaves committed copies intact. Subsequent
syncs scan the source again, including edits; no advancing timestamp cursor can
skip an unsaved page. Originals remain in Google throughout.

Unverified identities, changed Google questions, invalid choices, late submissions
and new submissions after solution generation remain copied records for staff
review. Staff may explicitly retain a copy as a source record without loading a
request; that action is audited and never deletes the copy. Copied data never
certifies eligibility, approves a request, reserves seats or sends offers.

## Recovery

If draft creation times out, CAP-SIS does not blindly create another form. Check
the owner's Google Drive. An empty matching draft can be recovered by its editor
form ID. If no draft exists, explicitly confirm that check before resetting the
creation attempt. The code has no Google response-deletion operation.

## References

- [Google Forms API](https://developers.google.com/workspace/forms/api/reference/rest)
- [Publish settings](https://developers.google.com/workspace/forms/api/reference/rest/v1/forms/setPublishSettings)
- [Response pagination](https://developers.google.com/workspace/forms/api/reference/rest/v1/forms.responses/list)
- [Verified email collection](https://developers.google.com/workspace/forms/api/reference/rest/v1/forms#EmailCollectionType)

# Google-hosted CAP-SIS student form

This standalone Apps Script web app works while CAP-SIS is offline. Students verify their university email with a code, fill the request form, and receive a receipt after their answers have been written to a private Google Sheet. Capacity requests list EECE courses only. The department supplies student schedules separately after requests close; CAP-SIS matches student IDs and resolves their CRNs against the same semester's RESIS catalog. Existing Google responses and decisions are preserved.

The form uses the department reference's teal geometric backdrop, a single pale sheet and numbered questions, split into pages. Course search filters the semester catalog as the student types. The held-section question appears only for section changes. Students explicitly opt in if any section works for them. A blank preference leaves the section choice unconfirmed. The default form asks for university ID, major, class and course request details, then lets students review their answers. Staff can enable supporting questions in the editor if needed. When enabled, Mobile No. has a country or region picker that defaults to Lebanon (+961). The calling code data comes from [Google libphonenumber](https://github.com/google/libphonenumber/blob/v9.0.17/resources/PhoneNumberMetadata.xml) (Apache-2.0). The standard questionnaire accepts nine-digit IDs from 201400000 through 202799999 by default. Staff can edit the bounds on Student details. The range travels with the template and configuration, and forms without a range still require nine digits.

This is a custom Google-hosted form backed by a private Google Sheet, not a native Google Forms questionnaire. Native Google Forms remains available as an alternative, with its standard dropdowns. Switching a semester requires closing native intake and connecting its custom deployment explicitly; source responses are preserved.

## Deploy once

1. Download the semester deployment ZIP from CAP-SIS's Google-hosted form controls. It contains a private pairing secret in `Bootstrap.gs`; do not commit or share it.
2. In the department Google account, create a standalone project at https://script.google.com/ . Add `Code.gs`, `Rules.gs` and `Bootstrap.gs`. In the Files panel, choose **+ → HTML** and enter **Index**. Check that the project shows `Index.html`. The ZIP includes the HTML file and an identical `Index-source.txt` that opens in Notepad. Paste the source into `Index.html`. Show the manifest in project settings and replace `appsscript.json`.
3. Deploy as a **web app**, executing as the department account, with access **Anyone**. Review Google's spreadsheet and email permissions. This exposes the form, not the private spreadsheet or response ledger. Keep the resulting spreadsheet private.
4. Paste the `/exec` deployment URL into CAP-SIS and connect. CAP-SIS checks that Apps Script can render the form, then configures the private Sheet. The form initially stays closed.
5. Preview and verify all questions and semester courses. Open intake from CAP-SIS when ready. Share the displayed student URL.

The spreadsheet is created automatically on the first configuration request. Its ID is retained in Script Properties as `LEDGER_ID`. Preserve that property and spreadsheet during code updates. The private pairing secret must match CAP-SIS's stored secret. This bundle is semester-specific; create a separate project for another semester so secrets and deployments remain independent.

## Operate

- Edit questions in CAP-SIS. Each new ZIP includes the saved setup in `form-definition.json` for reference. For a connected form, use **Prepare form and update link** to send the saved configuration to the existing deployment. RESIS sync refreshes the course catalog automatically for a connected custom form.
- Sync responses from the control page or run the existing scheduled `workflow.tasks.sync_google_forms` task. CAP-SIS stores immutable copies before importing. Repeated syncs retain one request per student/course, and changed/late/unmatched records wait for staff review.
- Close intake in CAP-SIS before generating a solution. Google also checks configured opening/closing dates at submission time, even if CAP-SIS is offline.
- Use a department Google Workspace account with an appropriate email quota for production. Verification codes use MailApp and are subject to Google's account quotas; deployment access may also be limited by your organization's policy.
- A browser page retains unsent answers only while it remains open. A receipt confirms that Google saved the original. Google Sheets is not a substitute for the department's retention and backup policy.

## Updating code

Create a new version of the **existing deployment**, keeping its URL, Script Properties, and ledger. Uploading a new deployment changes the URL and requires re-pairing. Never publish `Bootstrap.gs` in a repository or include it in student page content.

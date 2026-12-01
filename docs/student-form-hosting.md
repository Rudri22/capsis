# Student form hosting

The student frontend has a separate public Site at
https://capsis-student-requests.drprorudy.chatgpt.site/.
Share its URL with `?term=202720` for Spring 2026–2027.

The browser calls the Site's same-origin `/api/student` endpoint. The Worker relays
only four existing public student operations to Apps Script: read the form, request
a verification code, verify it, and submit a verified request. Google retains its
email limits, semester checks, answer validation, idempotent receipts and private
Sheet storage. Administrative configuration and response exports continue to use
the signed CAP-SIS bridge. No pairing key, Google cookie, or response-export access
is included in the Site. The Site does not create a submission database or log
request bodies. Student data passes through Sites/Cloudflare to Google; the owner
approved this hosting arrangement on November 14, 2026.

This avoids navigating the browser to Apps Script, whose multi-account routing
can fail for students signed into multiple Google accounts.

`GoogleIntakeConnection.deployment_url` remains the Apps Script backend.
`public_url` supplies the student-facing origin. Existing Google deployments and
Sheets must be retained. Apply migration `workflow.0021` and restart the local
development server after updating this model.

Shared source is in `integrations/google-student-form/`. Build the separate,
ignored `student-form-site` checkout with `workflow.google_intake.build_public_site`.
Its `.openai/hosting.json` retains Site ID
`appgprj_6af7f1135fd48191bf2bcdcdfd25e483`; use the Sites source and publication
workflow to update it, preserving its public audience. The deployed Worker targets
the existing Spring 2026–2027 Google backend. Connecting a different Google project
requires rebuilding and deploying the gateway for that backend before setting its
`public_url`; do not silently reuse this link for an unrelated deployment.

Run `node --test integrations/tests/google-student-form.test.cjs
integrations/tests/student-gateway.test.mjs` and the Django intake tests before
publishing changes. Routine checks must not send real emails or student submissions.

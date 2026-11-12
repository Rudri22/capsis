# Department semester setup

Create a semester from **Standard templates (editable)** or a saved usual setup. Only form settings, room defaults and course allowances are reused. Courses, registration snapshots, students, requests, decisions and collection dates start fresh.

## Before entering the Dashboard

New semesters open a focused five-step setup: **Sync semester courses → Prepare the student form → Confirm room limits → Set course seat allowances → Finish setup**. Only the active task is shown. Continue becomes available when that task is complete; Back allows corrections. Later tasks cannot be opened before earlier tasks are ready. The creation page asks only for semester and academic year; saved defaults remain available without an extra starting-choice selector. The Dashboard redirects authorized setup staff back here until setup is finished. Staff without setup permission see a setup-in-progress message. Navigation never marks setup complete.

The Finish action checks the saved catalog, current external form definition, course budgets and confirmed limits for named rooms. It does not require student requests or schedules, and does not open collection or generate a solution. Meeting/feasibility checks still run before analysis. Existing semesters retain access; this entry requirement applies to newly created semesters. Completion is stored separately from whether student intake has been published or opened.

The `workflow.0019` migration adds `SemesterSetup.onboarding_complete`. Run migrations after pulling. Existing rows start complete for compatibility; the new-semester creation flow explicitly starts unfinished. Completion is audited.

## After entering the Dashboard

1. **Sync semester courses.** Pair the Chrome extension to this CAP-SIS semester. Select the matching semester in RESIS and sync. EECE courses populate requests; the full catalog resolves registrations from every department.
2. **Prepare the student form.** Edit the standard questions, preview the result, connect Google and send the saved questions/course choices. Changing the saved definition makes this step incomplete until Google is updated.
3. **Collect student requests.** Share the public student link. At the end, close collection and sync responses. Copied responses awaiting schedule matching are preserved for the next step.
4. **Match student schedules.** Upload the department registration Excel, review term/CRN checks and confirm valid untimed courses. Import only after collection closes. The department schedule page provides weekly views and the original 53-column model-input Excel export.
5. **Set rooms and seat budgets.** Edit the downloaded templates or save individual course allowances on screen. Budget downloads list synced courses and existing default values; missing allowances stay blank. Room downloads include synced room names, with unknown limits left blank and marked uncertain. Enter explicit zero allowances when no extra seats are authorized. Shared-course budgets use the existing budget_group field.
6. **Review inputs and find a solution.** Check readiness, then continue to the Dashboard. Its existing generation checks remain authoritative. Review proposed placements before issuing offers.

Use **Save as the department’s usual setup** in step 5 to reuse room details, course allowances and form wording. Saving a usual setup does not modify another semester. Templates remain editable; previews validate imports before saving.

Navigation never marks a step complete. Status comes from saved data and existing readiness checks. Staff can revisit any step; existing collection/solution locks still protect edits. Training requires a schedule source captured before decisions; formatting or export does not turn final enrollment into request-time evidence.

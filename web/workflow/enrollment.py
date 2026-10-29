"""Private, previewed and confirmed snapshots; an upload never sends email."""

import csv
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook

from core.models import Section, Student, Term

from .models import EnrollmentBatch, Item
from .services import WorkflowError, latest_plan, record, revalidate, verification_change

HEADERS = ("student", "crn")
LIMIT = 5 * 1024 * 1024


def preview(term, actor, file, complete):
    raw = file.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise WorkflowError("Use an enrollment file smaller than 5 MB.")
    suffix = Path(file.name).suffix.lower()
    try:
        if suffix == ".csv":
            rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        elif suffix == ".xlsx":
            with ZipFile(io.BytesIO(raw)) as archive:
                if sum(info.file_size for info in archive.infolist()) > 50 * 1024 * 1024:
                    raise WorkflowError("The expanded Excel file is too large.")
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
            rows = list(book.active.iter_rows(values_only=True))
            book.close()
        else:
            raise WorkflowError("Choose a CSV or XLSX file.")
    except Exception as exc:
        raise WorkflowError("The file could not be read as CSV/XLSX.") from exc
    if not rows or tuple(str(v or "").strip() for v in rows[0]) != HEADERS:
        raise WorkflowError("Columns must be student,crn. Use CAP-SIS pseudonyms, not raw IDs.")
    students = set(Student.objects.filter(requests__term=term).values_list("pseudonym", flat=True))
    sections = set(term.sections.values_list("crn", flat=True))
    clean, seen = [], set()
    for number, row in enumerate(rows[1:], 2):
        if not any(v is not None and str(v).strip() for v in row):
            continue
        if len(row) != 2:
            raise WorkflowError(f"Row {number}: expected exactly two columns.")
        student, crn = (str(v).strip() if v is not None else "" for v in row)
        if student not in students or (crn and crn not in sections):
            raise WorkflowError(f"Row {number}: unknown student pseudonym or term section.")
        if (student, crn) in seen:
            raise WorkflowError(f"Row {number}: duplicate enrollment row.")
        seen.add((student, crn))
        clean.append({"student": student, "crn": crn})
    if not clean:
        raise WorkflowError("The enrollment file contains no records.")
    digest = hashlib.sha256(raw).hexdigest()
    warnings = []
    if EnrollmentBatch.objects.filter(
        term=term, digest=digest, confirmed_at__isnull=False
    ).exists():
        warnings.append("This exact file was confirmed before. Review before importing again.")
    if not complete:
        warnings.append(
            "Partial/delta coverage: missing records cannot reverse verified enrollment."
        )
    plan = latest_plan(term)
    if not plan or not plan.items.filter(approval="approved").exists():
        raise WorkflowError("Generate and approve a plan before previewing enrollment.")
    batch = EnrollmentBatch(
        plan=plan,
        reviewed_revisions={
            str(pk): revision
            for pk, revision in plan.items.filter(approval="approved").values_list("pk", "revision")
        },
        term=term,
        actor=actor,
        digest=digest,
        complete=complete,
        snapshot=clean,
        row_count=len(clean),
        warnings=warnings,
        filename=Path(file.name).name[:200],
    )
    batch.original_file.save(Path(file.name).name, ContentFile(raw), save=False)
    batch.save()
    return batch


def compare(item, rows, complete):
    records = {
        r["crn"] for r in rows if r["student"] == item.request.student.pseudonym and r["crn"]
    }
    offer = item.offers.filter(active=True, revision=item.revision).first()
    if offer and offer.reply == "declined":
        return "declined"
    if item.outcome == Item.Outcome.CANNOT or not item.section:
        return "needs_review" if records else "cannot_accommodate"
    if item.section.crn in records:
        if item.drop_section_id:
            if item.drop_section.crn in records:
                return "conditions_not_met"
            if not complete:
                return "unverified"  # absence of the dropped class is not proven by a delta
            if not offer or offer.reply != "accepted":
                return "awaiting_response"
        elif item.outcome == Item.Outcome.ALTERNATIVE and (not offer or offer.reply != "accepted"):
            return "awaiting_response"
        return "resolved"
    same_course = set(
        Section.objects.filter(term=item.plan.term, course=item.request.course).values_list(
            "crn", flat=True
        )
    )
    if records & same_course:
        return "needs_review"
    if not complete:
        return "unverified"
    setup = item.plan.term.workflow
    return (
        "needs_attention"
        if setup.registration_deadline and setup.registration_deadline <= timezone.now()
        else "awaiting_registration"
    )


@transaction.atomic
def confirm(batch, actor):
    Term.objects.select_for_update().get(pk=batch.term_id)
    batch = EnrollmentBatch.objects.select_for_update().get(pk=batch.pk)
    if batch.actor_id != actor.pk:
        raise WorkflowError("Only the uploader can confirm this preview.")
    if batch.confirmed_at:
        return batch
    plan = latest_plan(batch.term)
    if not plan:
        raise WorkflowError("Generate and approve a plan before verifying registrations.")
    revisions = {
        str(pk): revision
        for pk, revision in plan.items.filter(approval="approved").values_list("pk", "revision")
    }
    if batch.plan_id != plan.pk or batch.reviewed_revisions != revisions:
        raise WorkflowError("The reviewed plan changed after this preview. Upload a new preview.")
    errors = revalidate(plan)
    approved_ids = plan.items.filter(approval="approved").values_list("pk", flat=True)
    if any(errors[pk] for pk in approved_ids):
        raise WorkflowError("Revalidate the approved plan before confirming enrollment.")
    for item in plan.items.filter(approval=Item.Approval.APPROVED).select_related(
        "request__student", "request__course", "plan__term__workflow", "section", "drop_section"
    ):
        status = compare(item, batch.snapshot, batch.complete)
        evidence = {
            "batch": batch.pk,
            "plan_version": plan.version,
            "revision": item.revision,
            "complete": batch.complete,
            "crns": [
                r["crn"] for r in batch.snapshot if r["student"] == item.request.student.pseudonym
            ],
        }
        batch.changed += verification_change(item, status, evidence, batch)
        batch.matched += bool(evidence["crns"])
    batch.confirmed_at = timezone.now()
    batch.save(update_fields=["confirmed_at", "matched", "changed"])
    record(
        actor,
        batch.term,
        "confirm_enrollment",
        batch=batch.pk,
        complete=batch.complete,
        matched=batch.matched,
        changed=batch.changed,
    )
    return batch

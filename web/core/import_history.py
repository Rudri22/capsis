"""Aggregate import receipts. No files, row values or student identifiers are retained."""

import hashlib

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.urls import reverse


class ImportHistory(models.Model):
    class Dataset(models.TextChoices):
        SECTIONS = "sections", "Sections"
        REQUESTS = "requests", "Requests"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    term = models.ForeignKey("core.Term", on_delete=models.PROTECT)
    dataset_type = models.CharField(max_length=8, choices=Dataset.choices)
    imported_count = models.PositiveIntegerField()
    skipped_count = models.PositiveIntegerField(default=0)
    confirmation_digest = models.CharField(max_length=64, unique=True, editable=False)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name_plural = "import history"
        default_permissions = ("view",)

    def __str__(self):
        return f"Import #{self.pk}: {self.imported_count} {self.dataset_type}"

    def get_absolute_url(self):
        return reverse("core:import_history_detail", args=[self.pk])


@transaction.atomic
def confirm_import(source, kind, term, actor, token):
    """Serialize confirmations per term and commit rows and receipt together."""
    from workflow.services import setup_locked

    from .imports import save_import
    from .models import Term

    term = Term.objects.select_for_update().get(pk=term.pk)
    digest = hashlib.sha256(token.encode()).hexdigest()
    existing = ImportHistory.objects.filter(confirmation_digest=digest).first()
    if existing:
        return [], existing.imported_count, existing
    if kind == "sections" and setup_locked(term):
        raise ValidationError("Semester setup is complete and locked.")
    rows, count = save_import(source, kind, term)
    if not count:
        return rows, 0, None
    entry = ImportHistory.objects.create(
        actor=actor,
        term=term,
        dataset_type=kind,
        imported_count=count,
        skipped_count=sum(not row["include"] for row in rows),
        confirmation_digest=digest,
    )
    return rows, count, entry

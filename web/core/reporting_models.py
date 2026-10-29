"""Export metadata only; exported rows are never stored in the audit record."""

from django.conf import settings
from django.db import models


class ExportLog(models.Model):
    class Format(models.TextChoices):
        CSV = "csv", "CSV"
        XLSX = "xlsx", "Excel"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    term = models.ForeignKey("core.Term", on_delete=models.PROTECT)
    file_format = models.CharField(max_length=4, choices=Format.choices)
    row_count = models.PositiveIntegerField()

    class Meta:
        ordering = ["-created_at", "-pk"]
        default_permissions = ("view",)

    def __str__(self):
        return f"Export #{self.pk}: {self.row_count} rows ({self.file_format})"

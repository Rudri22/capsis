"""Google-hosted custom intake; Sheet originals remain independent of CAP-SIS."""

from django.db import models

from .google_models import GoogleFormResponse


class GoogleIntakeConnection(models.Model):
    term = models.OneToOneField("core.Term", on_delete=models.PROTECT, related_name="google_intake")
    deployment_url = models.URLField(max_length=600, blank=True)
    public_url = models.URLField(max_length=600, blank=True)
    spreadsheet_id = models.CharField(max_length=200, blank=True)
    definition_digest = models.CharField(max_length=64, blank=True)
    accepting = models.BooleanField(default=False)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    next_row = models.PositiveIntegerField(default=2)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_sync_error = models.CharField(max_length=300, blank=True)

    def __str__(self):
        return f"{self.term}: custom Google form"

    @property
    def responder_url(self):
        base = self.public_url or self.deployment_url
        return f"{base}?term={self.term.code}" if base else ""


class GoogleIntakeResponse(models.Model):
    connection = models.ForeignKey(
        GoogleIntakeConnection, on_delete=models.PROTECT, related_name="copies"
    )
    response_id = models.CharField(max_length=200)
    digest = models.CharField(max_length=64)
    payload = models.JSONField()
    copied_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True)
    respondent_email = models.EmailField(blank=True)
    email_verified = models.BooleanField(default=False)
    request = models.ForeignKey("core.Request", null=True, on_delete=models.PROTECT)
    state = models.CharField(
        max_length=12, choices=GoogleFormResponse.State.choices, default="copied"
    )
    issue = models.CharField(max_length=300, blank=True)
    definition = models.JSONField(default=dict)

    class Meta:
        ordering = ["-copied_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "response_id", "digest"], name="google_intake_copy_once"
            )
        ]

    def __str__(self):
        return f"Google student form source copy #{self.pk}"

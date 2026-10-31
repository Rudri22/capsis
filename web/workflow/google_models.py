"""Google retains originals; these models track connections and immutable local copies."""

from django.conf import settings
from django.db import models


class GoogleFormsAccount(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    google_subject = models.CharField(max_length=255)
    email = models.EmailField()
    connected_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.email


class GoogleFormConnection(models.Model):
    term = models.OneToOneField("core.Term", on_delete=models.PROTECT, related_name="google_form")
    account = models.ForeignKey(GoogleFormsAccount, null=True, on_delete=models.PROTECT)
    form_id = models.CharField(max_length=200, blank=True, unique=True, null=True)
    responder_url = models.URLField(max_length=600, blank=True)
    creation_pending = models.BooleanField(default=False)
    definition = models.JSONField(default=dict)
    definition_digest = models.CharField(max_length=64, blank=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_sync_error = models.CharField(max_length=300, blank=True)
    accepting = models.BooleanField(default=False)
    opened_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.term}: Google Forms"


class GoogleFormResponse(models.Model):
    class State(models.TextChoices):
        COPIED = "copied", "Needs review"
        IMPORTED = "imported", "Request loaded"
        DUPLICATE = "duplicate", "Existing request retained"
        SUPERSEDED = "superseded", "Newer copy available"
        REVIEWED = "reviewed", "Kept as source record"

    connection = models.ForeignKey(
        GoogleFormConnection, on_delete=models.PROTECT, related_name="copies"
    )
    response_id = models.CharField(max_length=200)
    digest = models.CharField(max_length=64)
    payload = models.JSONField()
    copied_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True)
    respondent_email = models.EmailField(blank=True)
    email_verified = models.BooleanField(default=False)
    request = models.ForeignKey("core.Request", null=True, on_delete=models.PROTECT)
    state = models.CharField(max_length=12, choices=State.choices, default=State.COPIED)
    issue = models.CharField(max_length=300, blank=True)
    definition = models.JSONField(default=dict)

    class Meta:
        ordering = ["-copied_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "response_id", "digest"], name="google_response_version_once"
            )
        ]

    def __str__(self):
        return f"Google response copy #{self.pk}"


class GoogleStudentIdentity(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.PROTECT)
    email = models.EmailField()
    roster = models.ForeignKey("workflow.SemesterStudent", on_delete=models.PROTECT)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    evidence = models.CharField(max_length=1000)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["term", "email"], name="google_term_email_once")
        ]

    def __str__(self):
        return f"{self.term}: verified Google account link"

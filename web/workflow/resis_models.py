"""Course-only RESIS observations and a revocable, semester-scoped browser connection."""

from django.conf import settings
from django.db import models


class ResisConnection(models.Model):
    term = models.OneToOneField("core.Term", on_delete=models.PROTECT, related_name="resis")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    pairing_hash = models.CharField(max_length=64, blank=True)
    pairing_expires = models.DateTimeField(null=True)
    token_hash = models.CharField(max_length=64, blank=True)
    enabled = models.BooleanField(default=False)
    last_received = models.DateTimeField(null=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    resis_open = models.BooleanField(default=False)
    sync_requested = models.BooleanField(default=False)
    last_error = models.CharField(max_length=250, blank=True)

    def __str__(self):
        return f"{self.term}: RESIS connection"


class ResisSnapshot(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.PROTECT, related_name="resis_snapshots")
    source_updated_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)
    digest = models.CharField(max_length=64)
    courses = models.JSONField()
    applied = models.BooleanField(default=False)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-source_updated_at", "-pk"]
        constraints = [
            models.UniqueConstraint(fields=["term", "digest"], name="resis_snapshot_once")
        ]

    def __str__(self):
        return f"{self.term}: RESIS {self.source_updated_at.isoformat()}"

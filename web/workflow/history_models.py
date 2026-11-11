"""Imported historical observations, kept separate from live placement decisions."""

from django.conf import settings
from django.db import models

OUTCOMES = {
    "placed_requested": "Placed in requested section",
    "placed_alternative": "Placed in alternative section",
    "placed_new_section": "Placed in a new section",
    "rejected": "Rejected by staff",
    "not_placed": "Not found in final course schedule",
    "already_registered": "Already registered",
    "duplicate": "Duplicate request",
    "withdrawn": "Withdrawn",
    "unresolved": "No recorded outcome",
    "placed_section_unknown": "Placement recorded; section unknown",
}


class HistoricalBatch(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.PROTECT, related_name="history_imports")
    digest = models.CharField(max_length=64)
    active = models.BooleanField(default=True)
    imported_at = models.DateTimeField(auto_now_add=True)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    counts = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["term", "digest"], name="historical_term_digest"),
            models.UniqueConstraint(
                fields=["term"], condition=models.Q(active=True), name="one_active_historical_batch"
            ),
        ]

    def __str__(self):
        return f"{self.term}: imported history"


class HistoricalRequest(models.Model):
    batch = models.ForeignKey(HistoricalBatch, on_delete=models.PROTECT, related_name="requests")
    source_id = models.CharField(max_length=80)
    student = models.CharField(max_length=20)
    course = models.CharField(max_length=20)
    major = models.CharField(max_length=40, blank=True)
    class_code = models.CharField(max_length=40, blank=True)
    error_type = models.CharField(max_length=20, blank=True)
    requested_crn = models.CharField(max_length=10, blank=True)
    submitted_at = models.DateTimeField(null=True)
    outcome = models.CharField(max_length=40)
    placed_crn = models.CharField(max_length=10, blank=True)
    evidence_source = models.CharField(max_length=20, blank=True)
    confidence = models.CharField(max_length=10, blank=True)
    request_data = models.JSONField(default=dict)
    decision_data = models.JSONField(default=dict)

    class Meta:
        ordering = ["submitted_at", "source_id"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "source_id"], name="historical_request_id"),
            models.UniqueConstraint(
                fields=["batch", "student", "course"],
                condition=~models.Q(outcome="duplicate"),
                name="historical_student_course_once",
            ),
        ]
        indexes = [
            models.Index(fields=["batch", "course"]),
            models.Index(fields=["batch", "student"]),
        ]

    def __str__(self):
        return f"Historical request {self.source_id}"

    @property
    def outcome_label(self):
        return OUTCOMES.get(self.outcome, "No recorded outcome")

    @property
    def evidence_label(self):
        return {
            "staff_note": "Staff record",
            "override": "Override record",
            "schedule": "Final schedule observation",
        }.get(self.evidence_source, "Not recorded")


class HistoricalEnrollment(models.Model):
    batch = models.ForeignKey(HistoricalBatch, on_delete=models.PROTECT, related_name="enrollments")
    student = models.CharField(max_length=20)
    course = models.CharField(max_length=20)
    crn = models.CharField(max_length=10)
    meetings = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "student", "course", "crn"], name="historical_enrollment_identity"
            )
        ]
        indexes = [models.Index(fields=["batch", "student"])]

    def __str__(self):
        return f"Historical enrollment: {self.course} ({self.crn})"


class HistoricalOverride(models.Model):
    batch = models.ForeignKey(HistoricalBatch, on_delete=models.PROTECT, related_name="overrides")
    source_row = models.PositiveIntegerField()
    student = models.CharField(max_length=20)
    course = models.CharField(max_length=20)
    crn = models.CharField(max_length=10, blank=True)
    code = models.CharField(max_length=80)
    used = models.BooleanField()
    activity_date = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["batch", "source_row"], name="historical_override_row")
        ]
        indexes = [models.Index(fields=["batch", "student"])]

    def __str__(self):
        return f"Historical override: {self.course} ({self.code})"

"""Department registration files and RESIS-backed, semester-scoped schedules."""

from django.conf import settings
from django.db import models


class ScheduleBatch(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.PROTECT, related_name="schedule_batches")
    snapshot = models.ForeignKey("workflow.ResisSnapshot", on_delete=models.PROTECT)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    captured_at = models.DateTimeField()
    source_name = models.CharField(max_length=200)
    digest = models.CharField(max_length=64)
    stats = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["term", "digest", "snapshot"], name="schedule_source_once"
            )
        ]

    def __str__(self):
        return f"{self.term}: schedule import #{self.pk}"


class DepartmentSchedule(models.Model):
    term = models.ForeignKey(
        "core.Term", on_delete=models.PROTECT, related_name="department_schedules"
    )
    student_key = models.CharField(max_length=64)
    student = models.ForeignKey(
        "core.Student",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="department_schedules",
    )
    batch = models.ForeignKey(ScheduleBatch, on_delete=models.PROTECT, related_name="schedules")
    crns = models.JSONField(default=list)
    profile = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["term", "student_key"], name="department_student_schedule_once"
            ),
            models.UniqueConstraint(
                fields=["term", "student"], name="one_bound_student_schedule_per_term"
            ),
        ]

    def __str__(self):
        return f"{self.term}: schedule #{self.pk}"

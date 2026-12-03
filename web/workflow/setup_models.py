"""Department semester setup, reusable presets and authenticated student intake."""

from django.conf import settings
from django.db import models


class SemesterPreset(models.Model):
    name = models.CharField(max_length=80, unique=True)
    is_default = models.BooleanField(default=False)
    form_title = models.CharField(max_length=100, default="Course request")
    instructions = models.TextField(blank=True)
    request_types = models.JSONField(default=list)
    form_schema = models.JSONField(default=dict, blank=True)
    rooms = models.JSONField(default=list)
    budgets = models.JSONField(default=list)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="one_department_default_preset",
            )
        ]

    def __str__(self):
        return self.name


class SemesterSetup(models.Model):
    term = models.OneToOneField("core.Term", on_delete=models.CASCADE, related_name="setup")
    preset = models.ForeignKey(SemesterPreset, null=True, blank=True, on_delete=models.SET_NULL)
    form_title = models.CharField(max_length=100, default="Course request")
    instructions = models.TextField(blank=True)
    request_types = models.JSONField(default=list)
    form_schema = models.JSONField(default=dict, blank=True)
    published = models.BooleanField(default=False)
    # Existing semesters stay accessible; the create flow explicitly starts new ones unfinished.
    onboarding_complete = models.BooleanField(default=True)
    intake_provider = models.CharField(
        max_length=10,
        default="google",
        choices=[
            ("internal", "CAP-SIS hosted"),
            ("google", "Google Forms"),
            ("google_app", "Google-hosted custom form"),
        ],
    )

    def __str__(self):
        return f"{self.term}: setup"


class SemesterRoom(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.CASCADE, related_name="setup_rooms")
    room = models.CharField(max_length=40)
    capacity = models.PositiveSmallIntegerField()
    status = models.CharField(
        max_length=20,
        default="confirmed",
        choices=[("confirmed", "Confirmed"), ("uncertain", "Needs confirmation")],
    )

    class Meta:
        ordering = ["room"]
        constraints = [
            models.UniqueConstraint(fields=["term", "room"], name="semester_room_identity")
        ]

    def __str__(self):
        return f"{self.room}: {self.capacity}"


class SemesterStudent(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.CASCADE, related_name="student_roster")
    access = models.ForeignKey("workflow.StudentAccess", on_delete=models.PROTECT)
    major = models.CharField(max_length=10)
    class_code = models.CharField(max_length=5)
    class_level = models.PositiveSmallIntegerField()
    schedule_confirmed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["term", "access"], name="semester_student_identity")
        ]

    def __str__(self):
        return f"{self.term}: {self.access.student.pseudonym}"


class StudentSubmission(models.Model):
    request = models.OneToOneField(
        "core.Request", on_delete=models.PROTECT, related_name="submission"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT
    )
    reason = models.TextField(blank=True)
    answers = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Student submission for request {self.request_id}"

    @property
    def preferred_sections(self):
        return next(
            (answer for answer in self.answers if answer.get("id") == "preferred_sections"),
            {},
        )

    @property
    def student_notes(self):
        """Current form notes and older explanation fields, without duplicate text."""
        values = [self.reason]
        values.extend(answer.get("value", "") for answer in self.answers
                      if answer.get("id") in {"note", "reason", "explanation"})
        return list(dict.fromkeys(value.strip() for value in values
                                  if isinstance(value, str) and value.strip()))

"""CAP-SIS data model.

This is the shared contract between tasks: uploads and the demo generator write these tables,
the engine writes Suggestions, and the review screens read them and write Decisions.
Core student records use pseudonyms. Private intake responses retain the supporting
details submitted by students, separately from verified roster records.
"""

from django.conf import settings
from django.db import models

from .import_history import ImportHistory  # noqa: F401
from .reporting_models import ExportLog  # noqa: F401

DAY_CODES = "MTWRFSU"  # Monday..Sunday; U = Sunday; R = Thursday (AUB convention)


class Term(models.Model):
    class TermType(models.TextChoices):
        FALL = "fall", "Fall"
        SPRING = "spring", "Spring"
        SUMMER = "summer", "Summer"

    code = models.CharField(max_length=6, unique=True, help_text="Banner term code, e.g. 202620")
    name = models.CharField(max_length=40, help_text="e.g. Spring 2025-2026")
    term_type = models.CharField(max_length=6, choices=TermType.choices)
    is_active = models.BooleanField(default=False)

    class Meta:
        ordering = ["-code"]

    def __str__(self):
        return self.name


class Course(models.Model):
    code = models.CharField(max_length=20, unique=True, help_text="Canonical code, e.g. EECE 430")
    title = models.CharField(max_length=120, blank=True)
    level = models.PositiveSmallIntegerField(help_text="Hundreds digit x100, e.g. 400")
    is_lab = models.BooleanField(default=False)
    is_grad = models.BooleanField(default=False)
    cross_listed_as = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code


class Section(models.Model):
    term = models.ForeignKey(Term, on_delete=models.CASCADE, related_name="sections")
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="sections")
    crn = models.CharField(max_length=10)
    number = models.CharField(max_length=5, help_text="Section number, e.g. 1")
    days = models.CharField(max_length=7, blank=True, help_text="Day letters, e.g. MWF or TR")
    start_minute = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Minutes after midnight"
    )
    end_minute = models.PositiveSmallIntegerField(null=True, blank=True)
    instructor = models.CharField(max_length=120, blank=True)
    room = models.CharField(max_length=40, blank=True)
    capacity = models.PositiveSmallIntegerField(null=True, blank=True)
    room_capacity = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["course__code", "number"]
        constraints = [models.UniqueConstraint(fields=["term", "crn"], name="unique_crn_per_term")]

    def __str__(self):
        return f"{self.course.code} sec {self.number} ({self.crn})"

    @property
    def time_label(self) -> str:
        if self.start_minute is None or self.end_minute is None:
            return "TBA"

        def fmt(m):
            return f"{m // 60}:{m % 60:02d}"

        return f"{self.days} {fmt(self.start_minute)}-{fmt(self.end_minute)}"

    @property
    def room_slack(self):
        """Seats the room could still hold beyond the section capacity (can staff add seats?)."""
        if self.capacity is None or self.room_capacity is None:
            return None
        return self.room_capacity - self.capacity

    def overlaps(self, other: "Section") -> int:
        """Minutes of weekly overlap with another section (0 = no clash)."""
        if None in (self.start_minute, self.end_minute, other.start_minute, other.end_minute):
            return 0
        shared_days = set(self.days) & set(other.days)
        if not shared_days:
            return 0
        start = max(self.start_minute, other.start_minute)
        minutes = min(self.end_minute, other.end_minute) - start
        return max(0, minutes) * len(shared_days)


class Student(models.Model):
    """A student known only by pseudonym (see the preprocessing plan, SCRUM-8)."""

    pseudonym = models.CharField(max_length=20, unique=True)
    major = models.CharField(max_length=10)
    class_code = models.CharField(max_length=5, help_text="E1-E4, GR, PhD")
    class_level = models.PositiveSmallIntegerField(help_text="1-6, ordinal version of class_code")
    current_sections = models.ManyToManyField(Section, blank=True, related_name="enrolled_students")

    class Meta:
        ordering = ["pseudonym"]

    def __str__(self):
        return self.pseudonym


class Request(models.Model):
    class ErrorType(models.TextChoices):
        CAPACITY = "capacity", "Capacity"
        CLASS = "class", "Class restriction"
        PREREQ = "prereq", "Pre-requisite / test score"
        MAJOR = "major", "Major restriction"
        HOLD = "hold", "Hold restriction"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUGGESTED = "suggested", "Suggestion ready"
        APPROVED = "approved", "Approved"
        REVISED = "revised", "Approved (revised)"
        REJECTED = "rejected", "Rejected"

    term = models.ForeignKey(Term, on_delete=models.CASCADE, related_name="requests")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="requests")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="requests")
    requested_section = models.ForeignKey(
        Section, null=True, blank=True, on_delete=models.SET_NULL, related_name="requests"
    )
    error_type = models.CharField(max_length=10, choices=ErrorType.choices)
    has_petition = models.BooleanField(default=False)
    submitted_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    granted_section = models.ForeignKey(
        Section, null=True, blank=True, on_delete=models.SET_NULL, related_name="granted_requests"
    )

    class Meta:
        ordering = ["submitted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["term", "student", "course"], name="one_request_per_student_course"
            )
        ]
        permissions = [
            ("decide_request", "Can approve, revise or reject requests"),
            ("generate_suggestions", "Can run suggestion generation"),
            ("upload_data", "Can upload request and section files"),
            ("export_data", "Can export results"),
        ]

    def __str__(self):
        return f"{self.student} -> {self.course} ({self.get_status_display()})"

    def candidate_sections(self):
        """All sections of the requested course in this term: the options the model scores."""
        return Section.objects.filter(term=self.term, course=self.course)


class Suggestion(models.Model):
    request = models.ForeignKey(Request, on_delete=models.CASCADE, related_name="suggestions")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="suggestions")
    score = models.FloatField(help_text="Probability-like score in [0, 1]")
    rank = models.PositiveSmallIntegerField()
    model_version = models.CharField(max_length=40)
    reasons = models.JSONField(default=list, blank=True, help_text="Short explanations for staff")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["request", "rank"]
        constraints = [
            models.UniqueConstraint(
                fields=["request", "section", "model_version"], name="one_score_per_option"
            )
        ]

    def __str__(self):
        return f"{self.request_id}: {self.section} = {self.score:.2f}"


class Decision(models.Model):
    """Audit log: each approve, revise or reject with who, when, old and new value. Never edited."""

    class Action(models.TextChoices):
        APPROVE = "approve", "Approve"
        REVISE = "revise", "Revise"
        REJECT = "reject", "Reject"

    request = models.ForeignKey(Request, on_delete=models.CASCADE, related_name="decisions")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=10, choices=Action.choices)
    section = models.ForeignKey(Section, null=True, blank=True, on_delete=models.SET_NULL)
    previous_status = models.CharField(max_length=10)
    new_status = models.CharField(max_length=10)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.actor} {self.action} #{self.request_id} at {self.created_at:%Y-%m-%d %H:%M}"

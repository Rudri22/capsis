"""Versioned proposals, coordinator decisions, student consent and enrollment evidence."""

import uuid

from django.conf import settings
from django.db import models


class Semester(models.Model):
    term = models.OneToOneField("core.Term", on_delete=models.CASCADE, related_name="workflow")
    forms_open = models.BooleanField(default=True)
    opens_at = models.DateTimeField(null=True, blank=True)
    closes_at = models.DateTimeField(null=True, blank=True)
    registration_deadline = models.DateTimeField(null=True, blank=True)
    enrollment_complete = models.BooleanField(default=False)
    resource_reviewed = models.BooleanField(default=False)
    evidence = models.TextField(blank=True)
    automate_intake = models.BooleanField(default=False)
    intake_paused = models.BooleanField(default=False)
    intake_scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="scheduled_intakes",
    )

    def __str__(self):
        return str(self.term)


class CourseSeatBudget(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.CASCADE)
    course = models.ForeignKey("core.Course", on_delete=models.CASCADE)
    seats = models.PositiveSmallIntegerField()
    from_history = models.BooleanField(default=False)
    pool_key = models.CharField(max_length=100, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["term", "course"], name="course_seat_budget")
        ]

    def __str__(self):
        return f"{self.term}: {self.course} - {self.seats} extra seats"


class SeatHeadroom(models.Model):
    section = models.OneToOneField(
        "core.Section", null=True, blank=True, on_delete=models.SET_NULL, related_name="headroom"
    )
    term_name = models.CharField(max_length=100)
    crn = models.CharField(max_length=10)
    course_label = models.CharField(max_length=100)
    request_count = models.PositiveIntegerField()
    enrolled = models.PositiveIntegerField(null=True)
    public_capacity = models.PositiveIntegerField(null=True)
    room = models.CharField(max_length=40, blank=True)
    room_capacity = models.PositiveIntegerField(null=True)
    seats_left = models.IntegerField(null=True)
    note = models.TextField(blank=True)
    source_digest = models.CharField(max_length=64)
    captured_on = models.DateField()
    resources = models.JSONField(null=True, default=None, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["term_name", "crn"], name="headroom_term_crn")
        ]

    def __str__(self):
        return f"{self.term_name}: {self.course_label} ({self.crn})"


class Meeting(models.Model):
    section = models.ForeignKey("core.Section", on_delete=models.CASCADE, related_name="meetings")
    kind = models.CharField(max_length=20, default="lecture")
    days = models.CharField(max_length=7)
    start_minute = models.PositiveSmallIntegerField()
    end_minute = models.PositiveSmallIntegerField()
    room = models.CharField(max_length=40, blank=True)

    def __str__(self):
        return f"{self.section}: {self.kind} {self.days}"

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.start_minute >= self.end_minute or self.end_minute > 1440:
            raise ValidationError("A meeting must start before it ends within the same day.")
        if not self.days or set(self.days) - set("MTWRFSU"):
            raise ValidationError("Use day codes M, T, W, R, F, S, U.")


class ReviewFacts(models.Model):
    request = models.OneToOneField("core.Request", on_delete=models.CASCADE, related_name="facts")
    priority = models.PositiveSmallIntegerField(default=0)
    eligibility_verified = models.BooleanField(default=False)
    eligible = models.BooleanField(null=True, default=None)
    graduation_checked = models.BooleanField(default=False)
    major_exception_approved = models.BooleanField(default=False)
    drop_section = models.ForeignKey(
        "core.Section", null=True, blank=True, on_delete=models.SET_NULL
    )
    evidence = models.TextField(blank=True)

    def __str__(self):
        return f"Evidence for request #{self.request_id}"


class Plan(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.CASCADE, related_name="plans")
    version = models.PositiveIntegerField()
    active = models.BooleanField(default=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    solver_status = models.CharField(max_length=100)
    input_digest = models.CharField(max_length=64)
    warnings = models.JSONField(default=list)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["term", "version"], name="unique_workflow_plan_version"
            ),
            models.UniqueConstraint(
                fields=["term"], condition=models.Q(active=True), name="one_active_workflow_plan"
            ),
        ]

    def __str__(self):
        return f"{self.term}: plan {self.version}"


class Item(models.Model):
    class Outcome(models.TextChoices):
        ACCEPTED = "accepted", "Accepted"
        ALTERNATIVE = "alternative", "Alternative Section"
        CONDITIONAL = "conditional", "Conditional"
        CANNOT = "cannot", "Cannot Accommodate"

    class Approval(models.TextChoices):
        PENDING = "pending", "Awaiting review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected by coordinator"

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="items")
    request = models.ForeignKey("core.Request", on_delete=models.CASCADE, related_name="plan_items")
    original = models.JSONField()  # immutable model/rules proposal, separate from coordinator edit
    outcome = models.CharField(max_length=12, choices=Outcome.choices)
    section = models.ForeignKey(
        "core.Section", null=True, blank=True, on_delete=models.PROTECT, related_name="plan_items"
    )
    drop_section = models.ForeignKey(
        "core.Section",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="conditional_items",
    )
    reason = models.TextField()
    revision = models.PositiveIntegerField(default=1)
    approval = models.CharField(max_length=10, choices=Approval.choices, default=Approval.PENDING)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    reviewed_at = models.DateTimeField(null=True)
    validation_errors = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["plan", "request"], name="one_plan_item_per_request")
        ]
        ordering = ["request__submitted_at", "pk"]

    def __str__(self):
        return f"Plan item #{self.pk}: {self.get_outcome_display()}"


class Audit(models.Model):
    term = models.ForeignKey("core.Term", on_delete=models.CASCADE)
    item = models.ForeignKey(Item, null=True, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    data = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.action} at {self.created_at}"


class StudentAccess(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    student = models.OneToOneField("core.Student", on_delete=models.CASCADE)

    def __str__(self):
        return f"{self.student}: {self.user}"


class Offer(models.Model):
    class Reply(models.TextChoices):
        WAITING = "waiting", "Awaiting response"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="offers")
    revision = models.PositiveIntegerField()
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    active = models.BooleanField(default=True)
    expires_at = models.DateTimeField()
    reply = models.CharField(max_length=10, choices=Reply.choices, default=Reply.WAITING)
    replied_at = models.DateTimeField(null=True)
    delivery = models.CharField(max_length=10, default="pending")
    delivery_error = models.CharField(max_length=200, blank=True)
    recipient = models.EmailField()
    sent_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["item", "revision"], name="one_offer_per_item_revision")
        ]

    def __str__(self):
        return f"Offer #{self.pk}, revision {self.revision}"


class EnrollmentBatch(models.Model):
    term = models.ForeignKey(
        "core.Term", on_delete=models.PROTECT, related_name="enrollment_batches"
    )
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    original_file = models.FileField(upload_to="enrollment/%Y/%m/")
    filename = models.CharField(max_length=200)
    digest = models.CharField(max_length=64)
    complete = models.BooleanField(default=False)
    plan = models.ForeignKey(Plan, null=True, on_delete=models.PROTECT)
    reviewed_revisions = models.JSONField(default=dict)
    snapshot = models.JSONField()  # confirmed pseudonym/CRN rows; original is private storage
    row_count = models.PositiveIntegerField()
    matched = models.PositiveIntegerField(default=0)
    changed = models.PositiveIntegerField(default=0)
    warnings = models.JSONField(default=list)
    confirmed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"Enrollment import #{self.pk}: {self.filename}"


class Verification(models.Model):
    item = models.OneToOneField(Item, on_delete=models.CASCADE, related_name="verification")
    status = models.CharField(max_length=24, default="unverified")
    evidence = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Item #{self.item_id}: {self.status}"


class VerificationEvent(models.Model):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="verification_events")
    batch = models.ForeignKey(EnrollmentBatch, null=True, on_delete=models.PROTECT)
    previous = models.CharField(max_length=24)
    current = models.CharField(max_length=24)
    evidence = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.previous} → {self.current}"


class SectionRestriction(models.Model):
    section = models.OneToOneField(
        "core.Section", on_delete=models.CASCADE, related_name="workflow_restriction"
    )
    # Historical field; reserve is now room capacity minus the registration limit.
    additional_seats = models.PositiveSmallIntegerField(default=0)
    no_additional_students = models.BooleanField(default=False)
    allowed_majors = models.JSONField(default=list, blank=True)
    reason = models.CharField(max_length=500, blank=True)

    def __str__(self):
        return f"Restriction for {self.section}"


from .google_intake_models import GoogleIntakeConnection, GoogleIntakeResponse  # noqa: E402,F401
from .google_models import (  # noqa: E402,F401
    GoogleFormConnection,
    GoogleFormResponse,
    GoogleFormsAccount,
    GoogleStudentIdentity,
)
from .history_models import (  # noqa: E402,F401
    HistoricalBatch,
    HistoricalEnrollment,
    HistoricalOverride,
    HistoricalRequest,
)
from .resis_models import ResisConnection, ResisSnapshot  # noqa: E402,F401
from .schedule_models import DepartmentSchedule, ScheduleBatch  # noqa: E402,F401
from .setup_models import (  # noqa: E402,F401
    SemesterPreset,
    SemesterRoom,
    SemesterSetup,
    SemesterStudent,
    StudentSubmission,
)

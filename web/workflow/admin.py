from django.contrib import admin

from .models import (
    Audit,
    EnrollmentBatch,
    Item,
    Meeting,
    Offer,
    Plan,
    ReviewFacts,
    Semester,
    StudentAccess,
    Verification,
    VerificationEvent,
)


@admin.register(StudentAccess)
class StudentAccessAdmin(admin.ModelAdmin):
    list_display = ("student", "user")


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ("section", "kind", "days", "start_minute", "end_minute")


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


for model in (
    Audit,
    EnrollmentBatch,
    Item,
    Offer,
    Plan,
    ReviewFacts,
    Semester,
    Verification,
    VerificationEvent,
):
    admin.site.register(model, ReadOnlyAdmin)

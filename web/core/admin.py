from django.contrib import admin

from .import_history import ImportHistory
from .models import Course, Decision, Request, Section, Student, Suggestion, Term
from .reporting_models import ExportLog


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "term_type", "is_active")


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ("code", "title", "level", "is_lab", "is_grad")
    list_filter = ("level", "is_lab", "is_grad")
    search_fields = ("code", "title")


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ("course", "number", "crn", "term", "time_label", "capacity", "room_capacity")
    list_filter = ("term", "course__level")
    search_fields = ("crn", "course__code", "instructor")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("pseudonym", "major", "class_code")
    list_filter = ("major", "class_code")
    search_fields = ("pseudonym",)


class SuggestionInline(admin.TabularInline):
    model = Suggestion
    extra = 0
    readonly_fields = ("section", "score", "rank", "model_version", "reasons")


@admin.register(Request)
class RequestAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "course", "error_type", "status", "submitted_at")
    list_filter = ("term", "status", "error_type", "course")
    search_fields = ("student__pseudonym", "course__code")
    inlines = [SuggestionInline]


@admin.register(Decision)
class DecisionAdmin(admin.ModelAdmin):
    """Read-only: the audit log can be viewed, never changed or deleted."""

    list_display = ("created_at", "actor", "action", "request", "previous_status", "new_status")
    list_filter = ("action", "actor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ImportHistory)
class ImportHistoryAdmin(DecisionAdmin):
    list_display = (
        "created_at",
        "actor",
        "term",
        "dataset_type",
        "imported_count",
        "skipped_count",
    )
    list_filter = ("term", "dataset_type")


@admin.register(ExportLog)
class ExportLogAdmin(DecisionAdmin):
    list_display = ("created_at", "actor", "term", "file_format", "row_count")
    list_filter = ("term", "file_format")

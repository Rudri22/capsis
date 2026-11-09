"""Department form editor and a preview that never creates student requests."""

from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import permission_needed
from core.models import Request, Term

from . import services
from .intake_defaults import default_schema
from .intake_inventory import section_options
from .intake_schema import (
    CORE_QUESTIONS,
    CoreQuestionForm,
    ExtraQuestionSet,
    effective_fields,
    extra_initial,
    serialize_schema,
)
from .models import Semester
from .setup_forms import IntakeSettingsForm, StudentRequestForm
from .setup_models import SemesterPreset
from .setup_views import guard, location, mutable


def preview_context(term, setup):
    return {
        "term": term,
        "setup": setup,
        "form": StudentRequestForm(term=term, setup=setup),
        "section_options": section_options(term),
        "has_courses": term.sections.exists() if term else False,
    }


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def editor(request, pk=None):
    term = get_object_or_404(Term, pk=pk) if pk is not None else None
    if term:
        setup = guard(term)
        semester = Semester.objects.get(term=term)
    else:
        preset_id = request.GET.get("preset")
        if preset_id and (
            not preset_id.isascii() or not preset_id.isdecimal() or len(preset_id) > 18
        ):
            return HttpResponseBadRequest("Unknown form template.")
        setup = (
            get_object_or_404(SemesterPreset, pk=preset_id)
            if preset_id
            else SemesterPreset.objects.filter(name="Student request form").first()
        )
        setup = setup or SimpleNamespace(
            pk=None,
            name="Student request form",
            is_default=False,
            form_title="Course request",
            request_types=list(Request.ErrorType.values),
            form_schema=default_schema(),
            instructions="Submit a separate request for each course. Choose the registration "
            "error you received and tell the department what you need.",
        )
        semester = SimpleNamespace(
            opens_at=None, closes_at=None, registration_deadline=None, forms_open=False
        )
    data = request.POST if request.method == "POST" else None
    initial = {k: getattr(setup, k) for k in ("form_title", "instructions", "request_types")}
    initial.update(
        {k: getattr(semester, k) for k in ("opens_at", "closes_at", "registration_deadline")}
    )
    settings = IntakeSettingsForm(data, initial=initial, prefix="settings")
    if not term:
        for key in ("opens_at", "closes_at", "registration_deadline"):
            settings.fields.pop(key)
        settings.fields["template_name"] = forms.CharField(max_length=80, label="Template name")
        settings.fields["make_usual"] = forms.BooleanField(
            required=False, label="Use as the usual setup for new semesters"
        )
        settings.initial.update(template_name=setup.name, make_usual=setup.is_default)
    fields = effective_fields(setup.form_schema)
    core_forms = {
        key: CoreQuestionForm(data, key=key, initial=fields[key], prefix="question_" + key)
        for key in CORE_QUESTIONS
        if not (
            setup.form_schema.get("department_schedules")
            and key in {"current_schedule", "schedule_status", "other_courses"}
        )
    }
    extras = ExtraQuestionSet(data, initial=extra_initial(setup.form_schema), prefix="extra")
    current_preview = setup
    unsaved_preview = False
    editable = not semester.forms_open and (not term or not term.plans.exists())
    if request.method == "POST":
        action = request.POST.get("action")
        if action not in ("preview", "save"):
            return HttpResponseBadRequest("Unknown form action.")
        valid = [settings.is_valid(), extras.is_valid()] + [
            f.is_valid() for f in core_forms.values()
        ]
        if all(valid):
            schema = serialize_schema(core_forms, extras, base_schema=setup.form_schema)
            if action == "save":
                try:
                    with transaction.atomic():
                        if not term:
                            if settings.cleaned_data["make_usual"]:
                                SemesterPreset.objects.filter(is_default=True).update(
                                    is_default=False
                                )
                            preset, _ = SemesterPreset.objects.update_or_create(
                                name=settings.cleaned_data["template_name"],
                                defaults={
                                    **{
                                        k: settings.cleaned_data[k]
                                        for k in ("form_title", "instructions", "request_types")
                                    },
                                    "form_schema": schema,
                                    "is_default": settings.cleaned_data["make_usual"],
                                },
                            )
                            messages.success(
                                request,
                                "Form template saved. Choose it under Start with "
                                "when creating a semester.",
                            )
                            return redirect(
                                reverse("workflow:form_template_editor") + f"?preset={preset.pk}"
                            )
                        term = Term.objects.select_for_update().get(pk=pk)
                        setup = guard(term)
                        semester = Semester.objects.get(term=term)
                        mutable(term, semester)
                        for key in ("form_title", "instructions", "request_types"):
                            setattr(setup, key, settings.cleaned_data[key])
                        setup.form_schema = schema
                        setup.save()
                        for key in ("opens_at", "closes_at", "registration_deadline"):
                            setattr(semester, key, settings.cleaned_data[key])
                        semester.save()
                        services.record(
                            request.user,
                            term,
                            "student_form_saved",
                            request_types=setup.request_types,
                            extra_questions=len(schema["questions"]),
                        )
                    messages.success(
                        request,
                        "Student form saved. You can preview it or edit it again "
                        "before opening intake.",
                    )
                    return redirect(reverse("workflow:form_editor", args=[pk]))
                except (ValidationError, IntegrityError) as exc:
                    messages.error(
                        request,
                        " ".join(exc.messages)
                        if isinstance(exc, ValidationError)
                        else "Another template changed during saving. Refresh and try again.",
                    )
            else:
                current_preview = SimpleNamespace(
                    form_title=settings.cleaned_data["form_title"],
                    instructions=settings.cleaned_data["instructions"],
                    request_types=settings.cleaned_data["request_types"],
                    form_schema=schema,
                )
                unsaved_preview = True
        else:
            messages.error(request, "Check the highlighted questions. Changes have not been saved.")
    return render(
        request,
        "workflow/form_editor.html",
        {
            "term": term,
            "is_template": term is None,
            "saved_template_id": setup.pk if not term else None,
            "settings_form": settings,
            "core_forms": [
                {
                    "key": key,
                    "title": fields[key]["label"],
                    "form": f,
                    "mandatory": key in ("course", "error_type"),
                }
                for key, f in core_forms.items()
            ],
            "extras": extras,
            "editable": editable,
            "setup_url": location(term) if term else reverse("core:home"),
            "saved_preview_url": reverse("workflow:form_preview", args=[term.pk])
            if term
            else reverse("workflow:form_template_preview", args=[setup.pk])
            if setup.pk
            else None,
            "preview": preview_context(term, current_preview),
            "unsaved_preview": unsaved_preview,
        },
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def preview(request, pk):
    term = get_object_or_404(Term, pk=pk)
    setup = guard(term)
    return render(request, "workflow/form_preview.html", preview_context(term, setup))


@permission_needed("core.upload_data")
@require_GET
@never_cache
def template_preview(request, pk):
    setup = get_object_or_404(SemesterPreset, pk=pk)
    return render(request, "workflow/form_preview.html", preview_context(None, setup))

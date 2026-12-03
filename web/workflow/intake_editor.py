"""Department form editor and a preview that never creates student requests."""

from types import SimpleNamespace

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import permission_needed
from core.models import Request, Term

from . import google_intake, services
from .intake_defaults import GROUPS, default_schema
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


def preview_controls(term, setup):
    locked = services.setup_locked(term)
    return {
        "back_url": (
            reverse("workflow:semester_settings_hub", args=[term.pk])
            if locked
            else location(term, initial=not setup.onboarding_complete)
            + ("?step=form" if not setup.onboarding_complete else "")
        ),
        "can_edit_form": not locked and not term.workflow.forms_open and not term.plans.exists(),
        "form_controls_url": (
            reverse("workflow:google_intake", args=[term.pk])
            if not locked and setup.intake_provider == "google_app"
            else reverse("workflow:google_form", args=[term.pk])
            if not locked and setup.intake_provider == "google"
            else ""
        ),
    }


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
def editor(request, pk=None, *, visual=False):
    term = get_object_or_404(Term, pk=pk) if pk is not None else None
    if term:
        setup = guard(term)
        if visual:
            controls = preview_controls(term, setup)
            if setup.intake_provider != "google_app" or not controls["can_edit_form"]:
                if request.method == "POST":
                    raise PermissionDenied("This student form is read-only.")
                return render_google_preview(request, term, controls)
        elif services.setup_locked(term):
            if request.method == "POST":
                raise PermissionDenied("Semester setup is complete and locked.")
            return redirect("workflow:semester_settings_hub", pk=pk)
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
    from_preview = term is not None and request.GET.get("from") == "preview"
    saved_preview_url = reverse("workflow:form_preview", args=[term.pk]) if term else None
    if term and not visual and setup.intake_provider == "google_app" and request.method == "GET":
        return redirect(reverse("workflow:google_intake_preview", args=[pk]) + "?edit=1")
    data = request.POST if request.method == "POST" else None
    initial = {k: getattr(setup, k) for k in ("form_title", "instructions", "request_types")}
    initial.update(
        {k: getattr(semester, k) for k in ("opens_at", "closes_at", "registration_deadline")}
    )
    settings = IntakeSettingsForm(data, initial=initial, prefix="settings")
    period_fields = ("opens_at", "closes_at", "registration_deadline")
    if visual or not term:
        for key in period_fields:
            settings.fields.pop(key)
    if not term:
        settings.fields["template_name"] = forms.CharField(max_length=80, label="Template name")
        settings.fields["make_usual"] = forms.BooleanField(
            required=False, label="Use as the usual setup for new semesters"
        )
        settings.initial.update(template_name=setup.name, make_usual=setup.is_default)
    fields = effective_fields(setup.form_schema)
    if bounds := setup.form_schema.get("student_id_range"):
        fields["student_id"].update(id_min=f"{bounds[0]:09d}", id_max=f"{bounds[1]:09d}")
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
                        if not visual:
                            for key in period_fields:
                                setattr(semester, key, settings.cleaned_data[key])
                            if semester.opens_at and semester.closes_at:
                                semester.automate_intake = True
                                semester.intake_paused = False
                                semester.intake_scheduled_by = request.user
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
                    if visual:
                        return redirect("workflow:google_intake_preview", pk=pk)
                    if from_preview:
                        return redirect(saved_preview_url)
                    return redirect("workflow:form_editor", pk=pk)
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
    question_pages = {key: page for page, keys in GROUPS for key in keys}
    context = {
        "term": term,
        "is_template": term is None,
        "saved_template_id": setup.pk if not term else None,
        "settings_form": settings,
        "core_forms": [
            {
                "key": key,
                "page": question_pages[key],
                "title": fields[key]["label"],
                "form": f,
                "mandatory": key in ("course", "error_type"),
            }
            for key, f in core_forms.items()
        ],
        "extras": extras,
        "editable": editable,
        "setup_url": (
            saved_preview_url if from_preview else location(term) if term else reverse("core:home")
        ),
        "from_preview": from_preview,
        "saved_preview_url": saved_preview_url
        if term
        else reverse("workflow:form_template_preview", args=[setup.pk])
        if setup.pk
        else None,
        "unsaved_preview": unsaved_preview,
    }
    if visual:
        return render_google_preview(
            request,
            term,
            controls
            | context
            | {
                "show_editor": True,
                "preview_page": request.POST.get("preview_page", "0")[:2],
                "editing": request.method == "POST" or request.GET.get("edit") == "1",
            },
            preview_setup=current_preview,
        )
    context["preview"] = preview_context(term, current_preview)
    return render(request, "workflow/form_editor.html", context)


def render_google_preview(request, term, context, *, preview_setup=None):
    toolbar = render_to_string(
        "workflow/google_form_preview_toolbar.html",
        {"term": term, **context},
        request=request,
    )
    return HttpResponse(
        google_intake.html(term, preview=True, toolbar=toolbar, preview_setup=preview_setup),
        content_type="text/html",
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def preview(request, pk):
    term = get_object_or_404(Term, pk=pk)
    setup = guard(term)
    if setup.intake_provider == "google_app":
        return redirect("workflow:google_intake_preview", pk=pk)
    return render(
        request,
        "workflow/form_preview.html",
        preview_context(term, setup) | preview_controls(term, setup),
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def template_preview(request, pk):
    setup = get_object_or_404(SemesterPreset, pk=pk)
    return render(request, "workflow/form_preview.html", preview_context(None, setup))

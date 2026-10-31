"""Forms for semester setup and linked student requests."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django import forms
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core.models import Course, Request, Section, Term

from .setup_models import SemesterPreset


class BeirutDateTimeField(forms.DateTimeField):
    widget = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")

    def to_python(self, value):
        if not value:
            return None
        try:
            stamp = value if isinstance(value, datetime) else parse_datetime(value)
        except (ValueError, TypeError) as exc:
            raise forms.ValidationError("Enter a valid date and time.") from exc
        if stamp is None:
            raise forms.ValidationError("Enter a valid date and time.")
        return (
            timezone.make_aware(stamp, ZoneInfo("Asia/Beirut"))
            if timezone.is_naive(stamp)
            else stamp
        )


class NewSemesterForm(forms.Form):
    season = forms.ChoiceField(choices=Term.TermType.choices, label="Semester")
    year = forms.IntegerField(
        min_value=2020,
        max_value=2100,
        label="Academic year starts in",
        help_text="For 2026–2027, enter 2026.",
    )
    source = forms.ChoiceField(label="Start with", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        presets = list(SemesterPreset.objects.all())
        terms = Term.objects.filter(code__startswith="20").order_by("-code")
        self.fields["source"].choices = (
            [("", "Blank setup")]
            + [(f"p:{p.pk}", p.name + (" (usual)" if p.is_default else "")) for p in presets]
            + [(f"t:{t.pk}", f"Reuse {t.name} settings") for t in terms]
        )
        usual = next((p for p in presets if p.is_default), None)
        if usual:
            self.fields["source"].initial = f"p:{usual.pk}"

    def clean(self):
        data = super().clean()
        if data.get("season") and data.get("year"):
            suffix = {"fall": "10", "spring": "20", "summer": "30"}[data["season"]]
            code = f"{data['year']+1}{suffix}"
            if Term.objects.filter(code=code).exists():
                raise forms.ValidationError(
                    "This semester already exists. Select it to continue setup."
                )
            data["code"] = code
            data["name"] = (
                f"{dict(Term.TermType.choices)[data['season']]} {data['year']}-{data['year']+1}"
            )
        return data


class IntakeSettingsForm(forms.Form):
    form_title = forms.CharField(max_length=100, label="Form title")
    instructions = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 3}), max_length=2000
    )
    request_types = forms.MultipleChoiceField(
        choices=Request.ErrorType.choices,
        widget=forms.CheckboxSelectMultiple,
        label="Request types students can submit",
    )
    opens_at = BeirutDateTimeField(required=False, label="Opens (Beirut time)")
    closes_at = BeirutDateTimeField(required=False, label="Closes (Beirut time)")
    registration_deadline = BeirutDateTimeField(
        required=False, label="Registration deadline (optional)"
    )

    def clean(self):
        data = super().clean()
        if data.get("opens_at") and data.get("closes_at") and data["opens_at"] >= data["closes_at"]:
            self.add_error("closes_at", "Closing time must be after opening time.")
        if (
            data.get("registration_deadline")
            and data.get("closes_at")
            and data["registration_deadline"] < data["closes_at"]
        ):
            self.add_error(
                "registration_deadline", "Registration deadline must not precede form closure."
            )
        return data


class StudentRequestForm(forms.Form):
    course = forms.ModelChoiceField(queryset=Course.objects.none(), label="Course")
    requested_section = forms.ModelChoiceField(
        queryset=Section.objects.none(), required=False, empty_label="Any suitable section"
    )
    error_type = forms.ChoiceField(label="Request type")
    has_petition = forms.BooleanField(required=False, label="I have submitted a related petition")
    reason = forms.CharField(
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Explain your request (optional)",
    )

    def __init__(self, *args, term, setup, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = (
            Course.objects.filter(sections__term=term).distinct().order_by("code")
            if term
            else Course.objects.none()
        )
        self.fields["requested_section"].queryset = (
            term.sections.select_related("course").all() if term else Section.objects.none()
        )
        self.fields["course"].empty_label = "Select a course…"
        self.fields["error_type"].choices = [("", "Select a registration error…")] + [
            c for c in Request.ErrorType.choices if c[0] in setup.request_types
        ]
        from .intake_schema import apply_schema

        apply_schema(self, setup.form_schema)

    def clean(self):
        data = super().clean()
        if (
            data.get("requested_section")
            and data.get("course")
            and data["requested_section"].course_id != data["course"].pk
        ):
            self.add_error("requested_section", "Choose a section of the selected course.")
        return data

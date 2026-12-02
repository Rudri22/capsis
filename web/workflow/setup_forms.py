"""Forms for semester setup and linked student requests."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django import forms
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core.models import Course, Request, Section, Term

from .intake_defaults import GROUPS, NEW_QUESTIONS, question_choices
from .intake_inventory import section_label, section_options, sections_for_form
from .setup_models import SemesterPreset, SemesterSetup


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
    existing_term = None
    season = forms.ChoiceField(choices=Term.TermType.choices, label="Semester")
    year = forms.IntegerField(
        min_value=2020,
        max_value=2100,
        label="Academic year starts in",
    )
    source = forms.ChoiceField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, draft=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.draft = draft
        if draft:
            del self.fields["source"]
            return
        presets = list(SemesterPreset.objects.all())
        terms = (
            Term.objects.filter(code__startswith="20")
            .exclude(
                pk__in=SemesterSetup.objects.filter(form_schema__test_recreate_pending=True).values(
                    "term_id"
                )
            )
            .order_by("-code")
        )
        self.fields["source"].choices = (
            [("", "Standard templates (editable)")]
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
            self.existing_term = Term.objects.filter(code=code).first()
            pending = (
                self.existing_term
                and SemesterSetup.objects.filter(
                    term=self.existing_term, form_schema__test_recreate_pending=True
                ).exists()
            )
            if self.existing_term and self.existing_term != self.draft and not pending:
                raise forms.ValidationError(
                    "This semester already exists. Select it to continue setup."
                )
            if self.existing_term == self.draft:
                self.existing_term = None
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


class IntakePeriodForm(forms.Form):
    opens_at = BeirutDateTimeField(label="Opens (Beirut time)")
    closes_at = BeirutDateTimeField(label="Closes (Beirut time)")

    def clean(self):
        data = super().clean()
        if data.get("opens_at") and data.get("closes_at"):
            if data["closes_at"] <= data["opens_at"]:
                self.add_error("closes_at", "Choose a closing time after the opening time.")
            elif data["closes_at"] <= timezone.now():
                self.add_error("closes_at", "Choose a future closing time.")
        return data


class ReopenIntakeForm(forms.Form):
    closes_at = BeirutDateTimeField(label="New closing time (Beirut time)")

    def clean_closes_at(self):
        closes_at = self.cleaned_data["closes_at"]
        if closes_at <= timezone.now():
            raise forms.ValidationError("Choose a future closing time.")
        return closes_at


class StudentRequestForm(forms.Form):
    course = forms.ModelChoiceField(queryset=Course.objects.none(), label="Course")
    requested_section = forms.ModelChoiceField(
        queryset=Section.objects.none(), required=False, empty_label="Any suitable section"
    )
    error_type = forms.ChoiceField(label="Request type")
    has_petition = forms.BooleanField(
        required=False,
        label="Have you submitted a petition for this request?",
        widget=forms.Select(choices=[("", "Choose…"), ("True", "Yes"), ("False", "No")]),
    )
    reason = forms.CharField(
        max_length=2000,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Explain your request (optional)",
    )

    def __init__(self, *args, term, setup, allow_legacy_purpose=False, **kwargs):
        super().__init__(*args, **kwargs)
        inventory = sections_for_form(term)
        choices = question_choices(setup.form_schema)
        if allow_legacy_purpose:
            choices["request_purpose"] = [
                *choices["request_purpose"],
                ("conflict", "I have a timetable conflict"),
                ("other", "Another registration issue"),
            ]
        for key in NEW_QUESTIONS:
            if key in ("current_section",):
                field = forms.ModelChoiceField(queryset=inventory, required=False)
                field.label_from_instance = section_label
            elif key == "current_schedule":
                field = forms.MultipleChoiceField(
                    choices=[(str(s["id"]), s["label"]) for s in section_options(term)],
                    required=False,
                    widget=forms.SelectMultiple(attrs={"size": 6}),
                )
            elif key in ("alternative_sections", "preferred_sections"):
                field = forms.ModelMultipleChoiceField(
                    queryset=inventory,
                    required=False,
                    widget=forms.SelectMultiple(attrs={"size": 6}),
                )
                field.label_from_instance = section_label
            elif key in choices:
                field = forms.ChoiceField(choices=[("", "Choose…")] + choices[key])
            elif key == "mobile_number":
                field = forms.RegexField(
                    regex=r"^\+?[0-9 ()\-\.]+$",
                    max_length=32,
                    widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}),
                    error_messages={
                        "invalid": "Enter a valid mobile number, including country code."
                    },
                )
            elif key == "petition_number":
                field = forms.CharField(max_length=64, required=False)
            elif key == "other_courses":
                field = forms.CharField(
                    max_length=2000, required=False, widget=forms.Textarea(attrs={"rows": 3})
                )
            else:
                field = forms.CharField(max_length=100)
            self.fields[key] = field
        self.fields["student_id"].widget.attrs.update(
            inputmode="numeric",
            pattern="[0-9]{9}",
            minlength=9,
            maxlength=9,
            autocomplete="off",
            title="Enter exactly 9 digits.",
        )
        self.fields["course"].queryset = (
            Course.objects.filter(pk__in=inventory.values("course_id")).order_by("code")
            if term
            else Course.objects.none()
        )
        self.fields["requested_section"].queryset = inventory
        self.fields["requested_section"].label_from_instance = section_label
        self.fields["course"].empty_label = "Select a course…"
        self.fields["error_type"].choices = [("", "Select a registration error…")] + [
            c for c in Request.ErrorType.choices if c[0] in setup.request_types
        ]
        from .intake_schema import apply_schema

        if setup.form_schema.get("department_questionnaire"):
            self.fields["reason"] = forms.CharField(
                max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 4})
            )
        apply_schema(self, setup.form_schema)
        if "any_section" in self.fields and "requested_section" in self.fields:
            self.fields["requested_section"].empty_label = "Choose a section…"
            self.fields["requested_section"].required = False
        self.student_id_range = setup.form_schema.get("student_id_range")
        if self.student_id_range and "student_id" in self.fields:
            lower, upper = self.student_id_range
            self.fields["student_id"].widget.attrs.update(
                {"data-id-min": lower, "data-id-max": upper}
            )
            self.fields[
                "student_id"
            ].help_text = f"Enter an ID between {lower:09d} and {upper:09d}."
        if (
            allow_legacy_purpose
            and "request_purpose" in self.fields
            and "capacity" in setup.request_types
        ):
            self.fields["error_type"].choices.append(("no_error", "No registration error"))
        self.question_groups = [
            (title, [self[key] for key in keys if key in self.fields]) for title, keys in GROUPS
        ]
        extras = [self[key] for key in self.fields if key.startswith("answer_")]
        if extras:
            self.question_groups.insert(-1, ("Additional information", extras))

    def clean(self):
        data = super().clean()
        mobile = data.get("mobile_number")
        if mobile and not 7 <= sum(c in "0123456789" for c in mobile) <= 15:
            self.add_error("mobile_number", "Enter a mobile number with 7–15 digits.")
        course = data.get("course")
        preferred = list(data.get("preferred_sections") or ())
        choice_field = (
            "preferred_sections" if "preferred_sections" in self.fields else "requested_section"
        )
        chosen = preferred or ([data["requested_section"]] if data.get("requested_section") else [])
        if choice_field in self.fields and choice_field not in self.errors:
            if course and any(section.course_id != course.pk for section in chosen):
                self.add_error(choice_field, "Choose a section of the selected course.")
            elif data.get("any_section") == "yes" and chosen:
                self.add_error(choice_field, "Choose preferred CRNs or accept any section.")
            elif data.get("any_section") == "no" and not chosen:
                self.add_error(choice_field, "Choose at least one preferred CRN.")
        if "petition_number" in self.fields:
            if not data.get("has_petition"):
                data["petition_number"] = ""
            elif not data.get("petition_number") and "petition_number" not in self.errors:
                self.add_error("petition_number", "Enter the petition number.")
        if data.get("error_type") == "no_error":
            if data.get("request_purpose") not in ("section_change", "conflict"):
                self.add_error(
                    "error_type", "Choose the registration error shown for this request."
                )
            else:
                data["error_type"] = "capacity"
        current = data.get("current_section")
        if current and course and current.course_id != course.pk:
            self.add_error("current_section", "Choose a section of the requested course.")
        alternatives = data.get("alternative_sections")
        if (
            alternatives is not None
            and course
            and any(s.course_id != course.pk for s in alternatives)
        ):
            self.add_error(
                "alternative_sections", "Choose alternatives for the requested course only."
            )
        if data.get("request_purpose") == "section_change":
            if "current_section" not in self.fields or not current:
                self.add_error(
                    None, "For a section change, specify the section you currently hold."
                )
            elif current in chosen and choice_field not in self.errors:
                self.add_error(choice_field, "Choose sections different from the one you hold.")
        if preferred and choice_field not in self.errors and len(preferred) == 1:
            data["requested_section"] = preferred[0]
        schedule = data.get("current_schedule")
        if (
            data.get("schedule_status") == "listed"
            and not schedule
            and not data.get("other_courses")
        ):
            self.add_error(None, "Select your registered sections, or choose not registered yet.")
        if data.get("schedule_status") == "empty" and (schedule or data.get("other_courses")):
            self.add_error(None, "Remove the listed courses or change your registration answer.")
        if current and schedule is not None and str(current.pk) not in schedule:
            self.add_error(
                "current_schedule", "Include the section you currently hold in your schedule."
            )
        if data.get("student_id") and not data["student_id"].isascii():
            self.add_error("student_id", "Use the digits of your university student ID.")
        elif data.get("student_id") and (
            not data["student_id"].isdigit() or len(data["student_id"]) != 9
        ):
            self.add_error("student_id", "Enter a valid university student ID (exactly 9 digits).")
        elif data.get("student_id") and self.student_id_range:
            lower, upper = self.student_id_range
            if not lower <= int(data["student_id"]) <= upper:
                self.add_error("student_id", f"ID must be between {lower} and {upper}.")
        return data

"""Editable wording and additional questions; core request semantics stay fixed."""

from copy import deepcopy
from uuid import uuid4

from django import forms
from django.forms import BaseFormSet, formset_factory

from .intake_defaults import NEW_QUESTIONS

CORE_QUESTIONS = {
    "course": {
        "label": "Which course are you requesting?",
        "help_text": "Choose one course per request.",
        "required": True,
        "enabled": True,
    },
    "requested_section": {
        "label": "Preferred section",
        "help_text": "Choose a section, or let the department find a suitable one.",
        "required": False,
        "enabled": True,
    },
    "error_type": {
        "label": "What prevents you from registering?",
        "help_text": "Choose the registration error that applies to this request.",
        "required": True,
        "enabled": True,
    },
    "has_petition": {
        "label": "Have you submitted a petition for this request?",
        "help_text": "Select Yes if a related petition has been submitted; otherwise select No.",
        "required": False,
        "enabled": True,
    },
    "reason": {
        "label": "Explain your request",
        "help_text": "Include any information the department should consider.",
        "required": False,
        "enabled": True,
    },
}
MANDATORY = {"course", "error_type"}
CORE_QUESTIONS.update(
    {
        key: {"label": label, "help_text": help_text, "required": required, "enabled": False}
        for key, (label, help_text, required) in NEW_QUESTIONS.items()
    }
)
QUESTION_TYPES = [
    ("short_text", "Short answer"),
    ("long_text", "Paragraph"),
    ("single_choice", "Dropdown (one choice)"),
    ("multiple_choice", "Checkboxes (multiple choices)"),
    ("yes_no", "Yes / No"),
]


def effective_fields(schema):
    fields = deepcopy(CORE_QUESTIONS)
    for key, value in schema.get("fields", {}).items():
        if key in fields:
            fields[key].update(value)
    for key in MANDATORY:
        fields[key].update(enabled=True, required=True)
    if schema.get("department_schedules"):
        from .department_schedules import SCHEDULE_FIELDS

        for key in SCHEDULE_FIELDS:
            fields[key].update(enabled=False, required=False)
    # A required BooleanField would reject a valid "No" answer.
    fields["has_petition"]["required"] = False
    if schema.get("department_questionnaire"):
        fields["reason"]["required"] = False
    fields["petition_number"]["enabled"] &= fields["has_petition"]["enabled"]
    fields["petition_number"]["required"] = False
    return fields


class CoreQuestionForm(forms.Form):
    label = forms.CharField(max_length=120, label="Question wording")
    help_text = forms.CharField(max_length=300, required=False, label="Help text")
    enabled = forms.BooleanField(required=False, label="Show this question")
    required = forms.BooleanField(required=False, label="Require an answer")

    def __init__(self, *args, key, **kwargs):
        super().__init__(*args, **kwargs)
        if key in MANDATORY:
            self.fields["enabled"].disabled = True
            self.fields["required"].disabled = True
        if key == "has_petition":
            self.fields["required"].disabled = True
        if key == "student_id":
            for name, label in (
                ("id_min", "Lowest student ID"),
                ("id_max", "Highest student ID"),
            ):
                self.fields[name] = forms.RegexField(
                    regex=r"^[0-9]{9}$",
                    required=False,
                    label=label,
                    widget=forms.TextInput(attrs={"inputmode": "numeric", "maxlength": "9"}),
                    error_messages={"invalid": "Enter exactly nine digits."},
                )

    def clean(self):
        data = super().clean()
        if "id_min" not in self.fields or self.errors:
            return data
        bounds = ("id_min", "id_max")
        if not any(self.add_prefix(name) in self.data for name in bounds):
            data.update({name: self.initial.get(name, "") for name in bounds})
        low, high = (data[name] for name in bounds)
        if bool(low) != bool(high):
            self.add_error("id_max", "Enter both limits or leave both blank.")
        elif low and int(low) > int(high):
            self.add_error("id_max", "The highest ID must be at least the lowest ID.")
        return data


class ExtraQuestionForm(forms.Form):
    question_id = forms.UUIDField(required=False, widget=forms.HiddenInput)
    label = forms.CharField(max_length=120, label="Question")
    kind = forms.ChoiceField(choices=QUESTION_TYPES, label="Answer format")
    help_text = forms.CharField(max_length=300, required=False, label="Help text (optional)")
    required = forms.BooleanField(required=False, label="Require an answer")
    options = forms.CharField(
        max_length=2100,
        required=False,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Choices, one per line",
    )

    def clean(self):
        data = super().clean()
        options = [s.strip() for s in data.get("options", "").splitlines() if s.strip()]
        if data.get("kind") in ("single_choice", "multiple_choice"):
            if not 2 <= len(options) <= 20 or any(len(s) > 100 for s in options):
                self.add_error("options", "Enter 2–20 choices, each up to 100 characters.")
            if len({s.casefold() for s in options}) != len(options):
                self.add_error("options", "Each choice must be different.")
        else:
            options = []
        data["options_list"] = options
        data["question_id"] = data.get("question_id") or uuid4()
        return data


class UniqueQuestionSet(BaseFormSet):
    def add_fields(self, form, index):
        super().add_fields(form, index)
        if "DELETE" in form.fields:
            form.fields["DELETE"].label = "Remove this question"

    def clean(self):
        if any(self.errors):
            return
        ids = [
            f.cleaned_data["question_id"]
            for f in self.forms
            if f.cleaned_data and not f.cleaned_data.get("DELETE")
        ]
        if len(set(ids)) != len(ids):
            raise forms.ValidationError("Each additional question must have its own identifier.")


ExtraQuestionSet = formset_factory(
    ExtraQuestionForm,
    formset=UniqueQuestionSet,
    extra=0,
    can_delete=True,
    max_num=10,
    validate_max=True,
    absolute_max=20,
)


def extra_initial(schema):
    return [
        {**q, "question_id": q["id"], "options": "\n".join(q.get("options", []))}
        for q in schema.get("questions", [])
    ]


def serialize_schema(core_forms, question_set, base_schema=None):
    fields = {key: form.cleaned_data.copy() for key, form in core_forms.items()}
    base_schema = base_schema or {}
    bounds = base_schema.get("student_id_range")
    if "student_id" in fields:
        student_id = fields["student_id"]
        low = student_id.pop("id_min", None)
        high = student_id.pop("id_max", None)
        bounds = [int(low), int(high)] if low and high else None
    return {
        "department_schedules": bool(base_schema.get("department_schedules")),
        "class_standing_codes": bool(base_schema.get("class_standing_codes")),
        "department_questionnaire": bool(base_schema.get("department_questionnaire")),
        "student_id_range": bounds,
        "fields": fields,
        "questions": [
            {
                "id": str(f.cleaned_data["question_id"]),
                "label": f.cleaned_data["label"],
                "kind": f.cleaned_data["kind"],
                "help_text": f.cleaned_data["help_text"],
                "required": f.cleaned_data["required"],
                "options": f.cleaned_data["options_list"],
            }
            for f in question_set
            if f.cleaned_data and not f.cleaned_data.get("DELETE")
        ],
    }


def apply_schema(form, schema):
    for key, settings in effective_fields(schema).items():
        if not settings["enabled"]:
            form.fields.pop(key, None)
            continue
        field = form.fields[key]
        field.label = settings["label"]
        field.help_text = settings["help_text"]
        field.required = settings["required"]
        if key == "requested_section" and field.required:
            field.empty_label = "Choose a section…"
    for q in schema.get("questions", []):
        kwargs = {
            "label": q["label"],
            "help_text": q.get("help_text", ""),
            "required": q.get("required", False),
        }
        if q["kind"] == "yes_no":
            field = forms.ChoiceField(
                choices=[("", "Choose…"), ("yes", "Yes"), ("no", "No")], **kwargs
            )
        elif q["kind"] == "single_choice":
            field = forms.ChoiceField(
                choices=[("", "Choose…")] + [(v, v) for v in q["options"]], **kwargs
            )
        elif q["kind"] == "multiple_choice":
            field = forms.MultipleChoiceField(
                choices=[(v, v) for v in q["options"]],
                widget=forms.CheckboxSelectMultiple,
                **kwargs,
            )
        else:
            field = forms.CharField(
                max_length=2000 if q["kind"] == "long_text" else 300,
                widget=forms.Textarea(attrs={"rows": 3})
                if q["kind"] == "long_text"
                else forms.TextInput,
                **kwargs,
            )
        form.fields["answer_" + q["id"]] = field


def submission_answers(form, schema):
    answers = []
    for q in schema.get("questions", []):
        value = form.cleaned_data.get("answer_" + q["id"], "")
        display = ", ".join(value) if isinstance(value, list) else str(value)
        answers.append({"id": q["id"], "label": q["label"], "value": value, "display": display})
    for key in NEW_QUESTIONS:
        if key not in form.fields:
            continue
        value = form.cleaned_data.get(key, "")
        field = form.fields[key]
        if isinstance(field, forms.ModelMultipleChoiceField):
            display = "; ".join(field.label_from_instance(s) for s in value)
            value = [s.pk for s in value]
        elif isinstance(field, forms.ModelChoiceField):
            display = field.label_from_instance(value) if value else ""
            value = value.pk if value else None
        elif isinstance(field, forms.MultipleChoiceField):
            labels = dict(field.choices)
            display = "; ".join(str(labels[v]) for v in value)
        else:
            display = (
                str(dict(field.choices).get(value, value))
                if hasattr(field, "choices")
                else str(value)
            )
        answers.append({"id": key, "label": field.label, "value": value, "display": display})
    return answers

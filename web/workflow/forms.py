from django import forms

from core.models import Section

from .models import Item, Semester


class SemesterForm(forms.ModelForm):
    class Meta:
        model = Semester
        fields = [
            "opens_at",
            "closes_at",
            "registration_deadline",
            "evidence",
        ]
        widgets = {
            name: forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})
            for name in ("opens_at", "closes_at", "registration_deadline")
        }
        labels = {
            "enrollment_complete": "Baseline enrollment is complete and current",
            "resource_reviewed": "Department room and teaching constraints have been reviewed",
            "evidence": "Source, reviewer and supporting evidence",
        }

    def clean(self):
        data = super().clean()
        if data.get("opens_at") and data.get("closes_at") and data["closes_at"] <= data["opens_at"]:
            self.add_error("closes_at", "Closing time must be after opening time.")
        return data


class RevisionForm(forms.Form):
    eligible = forms.TypedChoiceField(
        choices=[("", "Not verified"), ("yes", "Eligible"), ("no", "Not eligible")],
        coerce=lambda value: value == "yes",
        empty_value=None,
        required=False,
        label="Eligibility result",
    )
    outcome = forms.ChoiceField(choices=Item.Outcome.choices)
    section = forms.ModelChoiceField(
        queryset=Section.objects.none(), required=False, empty_label="No section"
    )
    drop_section = forms.ModelChoiceField(
        queryset=Section.objects.none(), required=False, empty_label="No conditional drop"
    )
    priority = forms.IntegerField(
        min_value=0,
        max_value=100,
        initial=0,
        help_text="Use the department's priority policy. Higher values have priority.",
    )
    eligibility_verified = forms.BooleanField(
        required=False, label="Prerequisites, class/major eligibility and credit limits verified"
    )
    graduation_checked = forms.BooleanField(
        required=False,
        label="Conditional drop is authorized: course importance and graduation impact reviewed",
    )
    major_exception_approved = forms.BooleanField(
        required=False,
        label="An official major-restriction exception is approved (cite evidence below)",
    )
    reason = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Reason and supporting eligibility/priority evidence",
    )

    def __init__(self, *args, item, **kwargs):
        super().__init__(*args, **kwargs)
        from .services import course_family

        self.fields["section"].queryset = Section.objects.filter(
            term=item.plan.term, course_id__in=course_family(item.plan.term, item.request.course_id)
        )
        self.fields["drop_section"].queryset = item.request.student.current_sections.filter(
            term=item.plan.term
        ).exclude(course=item.request.course)

    def clean(self):
        data = super().clean()
        if data.get("major_exception_approved") and (
            not data.get("eligibility_verified") or data.get("eligible") is not True
        ):
            self.add_error(
                "major_exception_approved", "Verify eligibility before recording an exception."
            )
        if data.get("outcome") == Item.Outcome.CANNOT and data.get("section"):
            self.add_error("section", "Cannot Accommodate must not grant a section.")
        elif data.get("outcome") != Item.Outcome.CANNOT and not data.get("section"):
            self.add_error("section", "Choose a proposed section.")
        if data.get("outcome") == Item.Outcome.CONDITIONAL and not data.get("drop_section"):
            self.add_error("drop_section", "Choose the course/section proposed to be dropped.")
        return data


class EnrollmentForm(forms.Form):
    file = forms.FileField(
        label="Enrollment file (CSV or Excel)",
        widget=forms.FileInput(attrs={"accept": ".csv,.xlsx"}),
    )
    complete = forms.BooleanField(
        required=False,
        label="This is a complete semester snapshot, including all students and courses",
    )

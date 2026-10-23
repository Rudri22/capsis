from django import forms

from .imports import MAX_BYTES
from .models import Term


class UploadForm(forms.Form):
    term = forms.ModelChoiceField(queryset=Term.objects.all())
    kind = forms.ChoiceField(choices=[("sections", "Sections"), ("requests", "Requests")])
    file = forms.FileField(help_text="UTF-8 CSV or XLSX; up to 2 MB and 1,000 rows.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].label = "Data type"
        for field in self.fields.values():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            )
        self.fields["file"].widget.attrs["accept"] = ".csv,.xlsx"
        for name, field in self.fields.items():
            described_by = []
            if field.help_text:
                described_by.append(f"id_{name}_helptext")
            if self.is_bound and name in self.errors:
                described_by.append(f"id_{name}_error")
                field.widget.attrs["aria-invalid"] = "true"
            if described_by:
                field.widget.attrs["aria-describedby"] = " ".join(described_by)

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > MAX_BYTES:
            raise forms.ValidationError("File must be 2 MB or smaller.")
        return upload

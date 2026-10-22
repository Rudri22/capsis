from django import forms

from .imports import MAX_BYTES
from .models import Term


class UploadForm(forms.Form):
    term = forms.ModelChoiceField(queryset=Term.objects.all())
    kind = forms.ChoiceField(choices=[("sections", "Sections"), ("requests", "Requests")])
    file = forms.FileField(help_text="UTF-8 CSV or XLSX; up to 2 MB and 1,000 rows.")

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > MAX_BYTES:
            raise forms.ValidationError("File must be 2 MB or smaller.")
        return upload

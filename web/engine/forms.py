from django import forms

from core.models import Term


class GenerateForm(forms.Form):
    term = forms.ModelChoiceField(queryset=Term.objects.all())

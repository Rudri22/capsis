"""Department contact details stay editable and round-trip through Google intake."""

import pytest

from workflow.google_forms import definition
from workflow.intake_defaults import default_schema
from workflow.intake_schema import submission_answers
from workflow.setup_forms import StudentRequestForm
from workflow.setup_models import SemesterSetup

pytestmark = pytest.mark.django_db


def setup_with_mobile(term):
    schema = default_schema()
    schema["fields"]["mobile_number"]["enabled"] = True
    return SemesterSetup.objects.create(term=term, form_schema=schema)


def test_department_fields_are_in_google_form_and_contact_answer_is_preserved(term):
    setup = setup_with_mobile(term)
    form = StudentRequestForm({"mobile_number": "+961 3 123 456"}, term=term, setup=setup)
    form.is_valid()  # Other required answers are intentionally absent.
    assert "mobile_number" not in form.errors
    answer = next(
        a for a in submission_answers(form, setup.form_schema) if a["id"] == "mobile_number"
    )
    assert answer["value"] == "+961 3 123 456"
    compiled = definition(term)
    item = next(i for i in compiled["items"] if i["title"] == "Mobile No.")
    assert item["questionItem"]["question"]["required"]
    assert form.fields["course"].label == "Course no."
    assert form.fields["year_level"].label == "Class"


@pytest.mark.parametrize("number", ["call me", "123", "1234567890123456", "٣١٢٣٤٥٦٧"])
def test_invalid_mobile_number_is_rejected(term, number):
    setup = setup_with_mobile(term)
    form = StudentRequestForm({"mobile_number": number}, term=term, setup=setup)
    assert not form.is_valid()
    assert "mobile_number" in form.errors


def test_legacy_and_department_disabled_contact_field_stays_disabled(term):
    setup = SemesterSetup.objects.create(term=term, form_schema={})
    assert "mobile_number" not in StudentRequestForm(term=term, setup=setup).fields
    setup.form_schema = default_schema()
    setup.form_schema["fields"]["mobile_number"]["enabled"] = False
    assert "mobile_number" not in StudentRequestForm(term=term, setup=setup).fields

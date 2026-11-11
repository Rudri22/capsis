"""Semester inventory, supporting answers and safe Google draft refresh."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.utils import timezone

from core.models import Course, Section, Term
from workflow.google_client import GoogleError
from workflow.google_forms import definition, parsed_answers, refresh_course_choices
from workflow.google_models import GoogleFormConnection, GoogleFormsAccount
from workflow.intake_defaults import default_schema
from workflow.intake_inventory import section_options
from workflow.intake_schema import serialize_schema, submission_answers
from workflow.models import Meeting
from workflow.resis_models import ResisSnapshot
from workflow.setup_forms import StudentRequestForm
from workflow.setup_models import SemesterSetup

pytestmark = pytest.mark.django_db


def setup_for(term):
    # Existing Google Forms with student-declared schedules remain readable.
    schema = default_schema()
    schema["department_schedules"] = False
    for key in ("current_schedule", "schedule_status", "other_courses"):
        schema["fields"][key]["enabled"] = True
    return SemesterSetup.objects.create(term=term, form_schema=schema, request_types=["capacity"])


def answers(course):
    return {
        "course": course.pk,
        "error_type": "capacity",
        "requested_section": Section.objects.filter(course=course).order_by("pk").first().pk,
        "student_id": "202500015",
        "major": "CCE",
        "year_level": "SR",
        "request_purpose": "capacity",
        "schedule_status": "empty",
        "repeat_status": "failed",
        "required_this_term": "yes",
        "graduation_term": "this_term",
        "confirmation": "yes",
    }


@pytest.mark.parametrize("answer,expected", [("True", True), ("False", False)])
def test_petition_yes_no_preserves_false_answer(term, course, sections, answer, expected):
    setup = setup_for(term)
    form = StudentRequestForm({**answers(course), "has_petition": answer}, term=term, setup=setup)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["has_petition"] is expected


def test_class_standing_codes_preserve_legacy_form_answers(term, course, sections):
    setup = setup_for(term)
    form = StudentRequestForm(term=term, setup=setup)
    assert form.fields["year_level"].label == "Class standing"
    assert dict(form.fields["year_level"].choices) == {
        "": "Choose…",
        "SO": "Sophomore (SO)",
        "JR": "Junior (JR)",
        "SR": "Senior (SR)",
        "S4": "Fourth-Year Senior (S4)",
        "GR": "Graduate (GR)",
        "PH": "PhD (PH)",
        "Other": "Other",
    }
    assert serialize_schema({}, [], base_schema=setup.form_schema)["class_standing_codes"]
    setup.form_schema.pop("class_standing_codes")
    setup.save(update_fields=["form_schema"])
    legacy = StudentRequestForm({**answers(course), "year_level": "E3"}, term=term, setup=setup)
    assert legacy.is_valid(), legacy.errors
    assert definition(term)["support_choices"]["year_level"]["E3"] == "E3"


@pytest.mark.parametrize(
    "student_id, valid", [("12345678", False), ("1234567890", False), ("012345678", True)]
)
def test_student_id_requires_exactly_nine_digits(term, course, sections, student_id, valid):
    setup = setup_for(term)
    form = StudentRequestForm({**answers(course), "student_id": student_id}, term=term, setup=setup)
    assert form.is_valid() is valid, form.errors
    if valid:
        assert form.cleaned_data["student_id"] == student_id
    else:
        assert "student_id" in form.errors


def test_supporting_answers_required_and_saved_without_touching_roster(
    term, course, sections, student
):
    setup = setup_for(term)
    data = answers(course)
    form = StudentRequestForm(data, term=term, setup=setup)
    assert form.is_valid(), form.errors
    stored = {a["id"]: a for a in submission_answers(form, setup.form_schema)}
    assert stored["repeat_status"]["value"] == "failed"
    assert "previously failed" in stored["repeat_status"]["display"]
    assert not student.current_sections.exists()
    data.pop("repeat_status")
    assert "repeat_status" in StudentRequestForm(data, term=term, setup=setup).errors


def test_resis_inventory_excludes_absent_courses_and_other_semesters(term, course, sections):
    setup = setup_for(term)
    absent = Course.objects.create(code="EECE 200", level=200)
    Section.objects.create(term=term, course=absent, crn="29999", number="1")
    other = Term.objects.create(code="202710", name="Fall", term_type="fall")
    Section.objects.create(term=other, course=absent, crn="19999", number="1")
    ResisSnapshot.objects.create(
        term=term,
        source_updated_at=timezone.now(),
        digest="x",
        applied=True,
        courses=[{"crn": sections[0].crn, "course": course.code}],
    )
    form = StudentRequestForm(term=term, setup=setup)
    assert list(form.fields["course"].queryset) == [course]
    assert list(form.fields["requested_section"].queryset) == [sections[0]]
    d = definition(term)
    assert set(d["course_ids"]) == {course.code}
    assert set(d["section_ids"].values()) == {sections[0].pk}
    assert "9:00" in next(iter(d["section_ids"]))
    options = section_options(term)
    assert len(options) == 1
    assert options[0]["code"] == course.code
    assert options[0]["meetings"] == [{"days": "MWF", "start": 540, "end": 590}]


def test_section_change_and_schedule_consistency_validated_on_server(term, course, sections):
    setup = setup_for(term)
    setup.form_schema["fields"]["alternative_sections"]["enabled"] = True
    data = {**answers(course), "request_purpose": "section_change"}
    assert not StudentRequestForm(data, term=term, setup=setup).is_valid()
    data.update(
        current_section=sections[0].pk,
        requested_section=sections[1].pk,
        schedule_status="listed",
        current_schedule=[sections[0].pk],
    )
    data["error_type"] = "no_error"
    assert StudentRequestForm(data, term=term, setup=setup).is_valid()
    foreign = Course.objects.create(code="EECE 200", level=200)
    section = Section.objects.create(term=term, course=foreign, crn="29999", number="1")
    data["alternative_sections"] = [section.pk]
    assert "alternative_sections" in StudentRequestForm(data, term=term, setup=setup).errors


def test_timetable_keeps_all_meetings_and_unknown_times(term, course, sections):
    Meeting.objects.create(section=sections[0], days="MWF", start_minute=540, end_minute=590)
    Meeting.objects.create(
        section=sections[0], kind="lab", days="R", start_minute=840, end_minute=960
    )
    sections[1].start_minute = None
    sections[1].end_minute = None
    sections[1].save()
    options = {s["id"]: s for s in section_options(term)}
    assert options[sections[0].pk]["meetings"] == [
        {"days": "MWF", "start": 540, "end": 590},
        {"days": "R", "start": 840, "end": 960},
    ]
    assert options[sections[1].pk]["meetings"] == [{"days": "TR", "start": None, "end": None}]


def test_google_roundtrip_keeps_multi_section_answers(term, course, sections):
    setup = setup_for(term)
    d = definition(term)
    values = {
        **answers(course),
        "course": course.code,
        "error_type": "Capacity",
        "requested_section": next(iter(d["section_ids"])),
        "major": "CCE",
        "year_level": "Senior (SR)",
        "schedule_status": "I will list my currently registered courses below",
        "request_purpose": "The section is full",
        "repeat_status": "Yes, I previously failed it",
        "required_this_term": "Yes",
        "graduation_term": "At the end of this semester",
        "confirmation": "I have checked my answers and understand a seat is not guaranteed",
        "current_schedule": ", ".join(s.crn for s in sections),
        "alternative_sections": [],
        "has_petition": "No",
    }
    payload = {
        "answers": {
            qid: {
                "textAnswers": {
                    "answers": [
                        {"value": str(v)}
                        for v in (
                            values[key]
                            if isinstance(values.get(key), list)
                            else [values.get(key, "")]
                        )
                    ]
                }
            }
            for qid, key in d["mapping"].items()
        }
    }
    parsed = parsed_answers(SimpleNamespace(definition=d, payload=payload))
    form = StudentRequestForm(parsed, term=term, setup=setup)
    assert form.is_valid(), form.errors
    assert len(form.cleaned_data["current_schedule"]) == 2
    assert form.cleaned_data["repeat_status"] == "failed"
    assert len([i for i in d["items"] if "pageBreakItem" in i]) == 4


def test_google_crns_validate_deduplicate_and_keep_legacy_choices(term, course, sections):
    setup_for(term)
    d = definition(term)
    qid = next(qid for qid, key in d["mapping"].items() if key == "current_schedule")

    def parse(value, saved=d):
        return parsed_answers(
            SimpleNamespace(
                definition=saved,
                payload={"answers": {qid: {"textAnswers": {"answers": [{"value": value}]}}}},
            )
        )

    assert parse(f"{sections[0].crn}, {sections[0].crn}; {sections[1].crn}").getlist(
        "current_schedule"
    ) == [str(s.pk) for s in sections]
    assert parse("").getlist("current_schedule") == []
    for invalid in ["99999", "not a CRN", "1234"]:
        with pytest.raises(GoogleError):
            parse(invalid)
    legacy = {k: v for k, v in d.items() if k not in ("schedule_entry", "schedule_crns")}
    label = next(iter(d["section_ids"]))
    assert parse(label, legacy).getlist("current_schedule") == [str(sections[0].pk)]
    legacy_ids = {**d, "mapping": {q.lstrip("0"): key for q, key in d["mapping"].items()}}
    assert parse(sections[0].crn, legacy_ids).getlist("current_schedule") == [str(sections[0].pk)]


def test_sync_updates_only_closed_empty_google_draft(term, sections, admin_user):
    setup_for(term)
    account = GoogleFormsAccount.objects.create(
        user=admin_user, google_subject="x", email="a@example.edu"
    )
    connection = GoogleFormConnection.objects.create(
        term=term, account=account, form_id="form_id_12345"
    )
    with patch("workflow.google_forms.push") as push:
        assert "closed Google draft" in refresh_course_choices(term)
        push.assert_called_once()
    connection.accepting = True
    connection.save()
    with patch("workflow.google_forms.push") as push:
        assert "kept for staff review" in refresh_course_choices(term)
        push.assert_not_called()


def test_default_form_matches_the_training_data(term, course, sections):
    """The decision tree learns from past forms, so the default questions ask the same things:
    CSE as a major, the petition, the section tried, and graduation relative to the term."""
    setup = SemesterSetup.objects.create(
        term=term, form_schema=default_schema(), request_types=["capacity"]
    )
    form = StudentRequestForm(term=term, setup=setup)
    assert [v for v, _ in form.fields["major"].choices if v] == ["CCE", "ECE", "CSE", "Other"]
    assert "has_petition" in form.fields and not form.fields["has_petition"].required
    assert form.fields["requested_section"].required
    assert "requesting" in form.fields["year_level"].help_text
    assert [v for v, _ in form.fields["graduation_term"].choices if v] == [
        "this_term",
        "next_term",
        "later",
        "unsure",
    ]
    data = {**answers(course), "requested_section": ""}
    assert "requested_section" in StudentRequestForm(data, term=term, setup=setup).errors
    data["requested_section"] = sections[0].pk
    data["graduation_term"] = "Spring 2027"  # free text is no longer accepted
    assert "graduation_term" in StudentRequestForm(data, term=term, setup=setup).errors

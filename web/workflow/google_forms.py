"""Compile forms, retain every copied response version and load validated requests."""

import re
from types import SimpleNamespace
from urllib.parse import urlparse

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import QueryDict
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from core.models import Request, Term

from .google_client import Client, GoogleError, digest
from .google_models import GoogleFormResponse, GoogleStudentIdentity
from .intake_defaults import GROUPS, question_choices
from .intake_inventory import section_label, section_options, sections_for_form
from .intake_schema import effective_fields, submission_answers
from .models import Semester
from .setup_forms import StudentRequestForm
from .setup_models import SemesterSetup, StudentSubmission


def definition(term):
    setup = term.setup
    schema = setup.form_schema
    supporting_choices = question_choices(schema)
    fields = effective_fields(schema)
    inventory = sections_for_form(term)
    courses = list(
        inventory.values_list("course__code", "course_id").distinct().order_by("course__code")
    )
    sections = list(inventory)
    course_ids = dict(courses)
    section_ids = {section_label(s): s.pk for s in sections}
    schedule_inventory = section_options(term)
    schedule_ids = {s["label"]: s["id"] for s in schedule_inventory}
    schedule_crns = {s["crn"]: str(s["id"]) for s in schedule_inventory}
    errors = {
        label: code for code, label in Request.ErrorType.choices if code in setup.request_types
    }
    if fields["request_purpose"]["enabled"] and "capacity" in setup.request_types:
        errors["No registration error"] = "no_error"
    items, mapping = [], {}

    def add(key, label, help_text, required, *, options=None, kind="DROP_DOWN", paragraph=False):
        # Google IDs must fit its signed 32-bit hexadecimal identifier range.
        qid = digest({"term": term.pk, "field": key})[:7].zfill(8)
        if qid in mapping:
            raise GoogleError("Question identifiers conflict. Recreate this form template.")
        question = {"questionId": qid, "required": bool(required)}
        if options is None:
            question["textQuestion"] = {"paragraph": paragraph}
        else:
            question["choiceQuestion"] = {
                "type": kind,
                "options": [{"value": str(v)} for v in options],
            }
        items.append(
            {
                "itemId": qid,
                "title": label,
                "description": help_text,
                "questionItem": {"question": question},
            }
        )
        mapping[qid] = key

    choices = {
        "course": list(course_ids) or ["Courses not loaded yet"],
        "requested_section": (
            ["Any suitable section"]
            if not fields["requested_section"]["required"] and not fields["any_section"]["enabled"]
            else []
        )
        + list(section_ids),
        "error_type": list(errors),
        "has_petition": ["Yes", "No"],
        "current_section": ["Not currently registered in this course"] + list(section_ids),
        "alternative_sections": list(section_ids),
        "preferred_sections": list(section_ids),
        "current_schedule": None,
        **{key: [label for _, label in values] for key, values in supporting_choices.items()},
    }
    order = [key for _, keys in GROUPS for key in keys]
    group_starts = {}
    if fields["student_id"]["enabled"]:
        for title, keys in GROUPS:
            visible = [key for key in keys if fields[key]["enabled"]]
            if visible:
                group_starts[visible[0]] = title
    for key in order:
        settings = fields[key]
        if not settings["enabled"]:
            continue
        if key in group_starts:
            items.append(
                {
                    "itemId": digest({"term": term.pk, "group": group_starts[key]})[:7],
                    "title": group_starts[key],
                    **({"textItem": {}} if not items else {"pageBreakItem": {}}),
                }
            )
        options = choices.get(key)
        if options == []:
            options = ["Sections not loaded yet"]
        add(
            key,
            settings["label"],
            (
                "Enter the five-digit CRNs of your currently registered sections, "
                "separated by commas. Include courses from every department. "
                "Leave blank if you are not registered yet."
                if key == "current_schedule"
                else settings["help_text"]
            ),
            settings["required"]
            and not (key == "requested_section" and fields["any_section"]["enabled"]),
            options=options,
            kind="CHECKBOX"
            if key in ("alternative_sections", "preferred_sections", "current_schedule")
            else "RADIO"
            if key in ("error_type", "has_petition")
            else "DROP_DOWN",
            paragraph=key in ("reason", "other_courses"),
        )
    for q in schema.get("questions", []):
        options = q.get("options") if q["kind"] in ("single_choice", "multiple_choice") else None
        if q["kind"] == "yes_no":
            options = ["Yes", "No"]
        add(
            "answer_" + q["id"],
            q["label"],
            q.get("help_text", ""),
            q.get("required", False),
            options=options,
            kind="CHECKBOX" if q["kind"] == "multiple_choice" else "DROP_DOWN",
            paragraph=q["kind"] == "long_text",
        )
    if len({item["itemId"] for item in items}) != len(items):
        raise GoogleError("Form item identifiers conflict. Recreate this form template.")
    return {
        "title": f"{setup.form_title} — {term.name}",
        "description": setup.instructions,
        "items": items,
        "mapping": mapping,
        "course_ids": course_ids,
        "section_ids": section_ids,
        "schedule_ids": schedule_ids,
        "schedule_entry": "crns",
        "schedule_crns": schedule_crns,
        "errors": errors,
        "schema": schema,
        "request_types": setup.request_types,
        "support_choices": {
            key: {label: value for value, label in values}
            for key, values in supporting_choices.items()
            if fields[key]["enabled"]
        },
    }


@transaction.atomic
def refresh_course_choices(term):
    """Refresh an empty closed draft only; never edit a questionnaire already answered."""
    from .google_models import GoogleFormConnection

    Term.objects.select_for_update().get(pk=term.pk)
    connection = GoogleFormConnection.objects.filter(term=term).select_related("account").first()
    if not connection or not connection.form_id or not connection.account:
        return "Semester form choices updated in CAP-SIS."
    if connection.definition_digest == digest(definition(term)):
        return "Semester form choices are current."
    if connection.accepting or connection.copies.exists() or term.plans.exists():
        return "CAP-SIS choices updated. The shared Google questionnaire was kept for staff review."
    push(connection)
    return "Semester choices updated in CAP-SIS and the closed Google draft."


def responder_url(value):
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "docs.google.com"
        or not parsed.path.startswith("/forms/")
    ):
        raise GoogleError("Google did not return a valid student form URL.")
    return value


def push(connection, client=None):
    client = client or Client(connection.account)
    remote = client.get(connection.form_id)
    state = remote.get("publishSettings", {}).get("publishState", {})
    if state.get("isAcceptingResponses"):
        raise GoogleError("Close the Google form before updating its questions.")
    if connection.copies.exists() or client.page(connection.form_id, size=1).get("responses"):
        raise GoogleError(
            "This Google form has responses. Its questions are preserved; use a new "
            "semester/form for a changed questionnaire."
        )
    current = definition(connection.term)
    # Google does not expose response-validation rules through the Forms API.
    # Keep the Student ID item so a rule added in Google's editor survives sync.
    student_qid = next(
        (qid for qid, key in current["mapping"].items() if key == "student_id"), None
    )
    preserved = next(
        (
            item.get("itemId")
            for item in remote.get("items", [])
            if student_qid
            and item.get("questionItem", {})
            .get("question", {})
            .get("questionId", "")
            .lower()
            .zfill(8)
            == student_qid
            and "textQuestion" in item.get("questionItem", {}).get("question", {})
        ),
        None,
    )
    requests = [
        {"deleteItem": {"location": {"index": index}}}
        for index in reversed(range(len(remote.get("items", []))))
        if remote["items"][index].get("itemId") != preserved or preserved is None
    ]
    requests += [
        {
            "updateFormInfo": {
                "info": {"title": current["title"], "description": current["description"]},
                "updateMask": "title,description",
            }
        },
        {
            "updateSettings": {
                "settings": {"emailCollectionType": "VERIFIED"},
                "updateMask": "emailCollectionType",
            }
        },
    ]
    for index, item in enumerate(current["items"]):
        if (
            preserved
            and item.get("questionItem", {}).get("question", {}).get("questionId") == student_qid
        ):
            old = next(i for i in remote["items"] if i.get("itemId") == preserved)
            # Even a required-only question patch can reset Google's hidden
            # validation. Leave an unchanged question completely untouched.
            patch = {"itemId": preserved}
            masks = []
            for key in ("title", "description"):
                if old.get(key, "") != item.get(key, ""):
                    patch[key] = item.get(key, "")
                    masks.append(key)
            if (
                old["questionItem"]["question"].get("required", False)
                != item["questionItem"]["question"]["required"]
            ):
                patch["questionItem"] = {
                    "question": {"required": item["questionItem"]["question"]["required"]}
                }
                masks.append("questionItem.question.required")
            if masks:
                requests.append(
                    {
                        "updateItem": {
                            "item": patch,
                            "location": {"index": index},
                            "updateMask": ",".join(masks),
                        }
                    }
                )
        else:
            requests.append({"createItem": {"item": item, "location": {"index": index}}})
    client.update(
        connection.form_id,
        {"requests": requests, "writeControl": {"requiredRevisionId": remote["revisionId"]}},
    )
    connection.definition = current
    connection.definition_digest = digest(current)
    connection.responder_url = responder_url(remote["responderUri"])
    connection.save(update_fields=["definition", "definition_digest", "responder_url"])


def text_values(payload, qid):
    answer = payload.get("answers", {}).get(qid, {})
    return [a.get("value", "") for a in answer.get("textAnswers", {}).get("answers", [])]


def parsed_answers(copy):
    d = copy.definition
    data = QueryDict(mutable=True)
    # Google returns eight-digit hexadecimal IDs, including leading zeroes.
    # Older saved definitions used seven digits; accept both without losing answers.
    expected = {qid.lower().zfill(8): key for qid, key in d.get("mapping", {}).items()}
    raw_answers = copy.payload.get("answers", {})
    normalized = {qid.lower().zfill(8): answer for qid, answer in raw_answers.items()}
    if len(normalized) != len(raw_answers) or set(normalized) - set(expected):
        raise GoogleError("Google questions changed outside CAP-SIS. Review the saved response.")
    payload = {"answers": normalized}
    multiple = {
        "answer_" + q["id"]
        for q in d.get("schema", {}).get("questions", [])
        if q["kind"] == "multiple_choice"
    }
    multiple.update({"alternative_sections", "preferred_sections", "current_schedule"})
    yes_no = {
        "answer_" + q["id"]
        for q in d.get("schema", {}).get("questions", [])
        if q["kind"] == "yes_no"
    }
    for qid, key in expected.items():
        values = text_values(payload, qid)
        if any(not isinstance(v, str) or len(v) > 2000 for v in values):
            raise GoogleError("An answer is too long or invalid. Review the original in Google.")
        if key not in multiple and len(values) > 1:
            raise GoogleError("A single-answer question has multiple answers. Review the response.")
        value = values[0] if values else ""
        if key == "course":
            value = str(d.get("course_ids", {}).get(value, ""))
        elif key == "requested_section":
            if value and value != "Any suitable section" and value not in d.get("section_ids", {}):
                raise GoogleError("The preferred section does not match this semester's form.")
            value = str(d.get("section_ids", {}).get(value, ""))
        elif key == "current_schedule" and d.get("schedule_entry") == "crns":
            if len(values) > 1:
                raise GoogleError("The schedule CRN field must contain a single answer.")
            crns = re.split(r"[,;\s]+", value.strip()) if value.strip() else []
            lookup = d.get("schedule_crns", {})
            if any(not re.fullmatch(r"\d{5}", crn) or crn not in lookup for crn in crns):
                raise GoogleError("A registered CRN is invalid or not in this semester's catalog.")
            values = [lookup[crn] for crn in dict.fromkeys(crns)]
        elif key in (
            "current_section", "alternative_sections", "preferred_sections", "current_schedule"
        ):
            section_ids = (
                d.get("schedule_ids", d.get("section_ids", {}))
                if key == "current_schedule"
                else d.get("section_ids", {})
            )
            if key == "current_section" and value == "Not currently registered in this course":
                value = ""
            elif key == "current_section":
                if value and value not in section_ids:
                    raise GoogleError("The current section is not in this semester's form.")
                value = str(section_ids.get(value, ""))
            else:
                if any(v not in section_ids for v in values):
                    raise GoogleError("A section choice is not in this semester's form.")
                values = [str(section_ids[v]) for v in values]
        elif key in d.get("support_choices", {}):
            choices = d["support_choices"][key]
            if value and value not in choices:
                raise GoogleError("A supporting answer is not in this form's choices.")
            value = choices.get(value, "")
        elif key == "error_type":
            value = d.get("errors", {}).get(value, "")
        elif key == "has_petition":
            if value not in ("", "Yes", "No"):
                raise GoogleError("Petition status needs review.")
            value = "on" if value == "Yes" else ""
        elif key in yes_no:
            value = value.casefold()
        if key in multiple:
            data.setlist(key, values)
        else:
            data[key] = value
    return data


def issue(copy, message):
    copy.issue = message[:300]
    copy.save(update_fields=["issue"])
    return False


@transaction.atomic
def load_copy(
    copy, *, response_model=GoogleFormResponse, answer_parser=None, identity_resolver=None
):
    term = Term.objects.select_for_update().get(pk=copy.connection.term_id)
    copy = response_model.objects.select_for_update().get(pk=copy.pk)
    if copy.state != "copied":
        return False
    if copy.connection.copies.filter(response_id=copy.response_id, pk__gt=copy.pk).exists():
        copy.state = "superseded"
        copy.save(update_fields=["state"])
        return issue(
            copy, "A newer version of this response has been copied. Review the latest version."
        )
    prior = (
        copy.connection.copies.filter(response_id=copy.response_id, request__isnull=False)
        .exclude(pk=copy.pk)
        .first()
    )
    if prior:
        return issue(
            copy,
            "This Google response was edited after being loaded. The existing request "
            "is preserved for staff review.",
        )
    if term.plans.exists():
        return issue(
            copy,
            "A solution already exists. Review this new response before changing the "
            "semester's requests.",
        )
    if not copy.email_verified:
        return issue(
            copy,
            "Verified Google email collection was not enabled. Check identity before "
            "loading this response.",
        )
    if copy.definition.get("schema_matches") is False:
        return issue(
            copy,
            "The Google questions differ from the CAP-SIS definition. Review this copied response.",
        )
    link = (
        GoogleStudentIdentity.objects.filter(term=term, email=copy.respondent_email)
        .select_related("roster__access__student")
        .first()
    )
    roster = link.roster if link else None
    if not roster:
        matches = term.student_roster.filter(
            access__user__email__iexact=copy.respondent_email, access__user__is_active=True
        ).select_related("access__student")
        if copy.respondent_email and matches.count() == 1:
            roster = matches.first()
    department_identity = bool(term.setup.form_schema.get("department_schedules"))
    if department_identity:
        try:
            existing_student = roster.access.student if roster else None
            if identity_resolver:
                roster = identity_resolver(copy, term, existing_student=existing_student)
            else:
                from .department_schedules import identity_for

                roster = identity_for(
                    copy,
                    term,
                    existing_student=existing_student,
                    answers=(answer_parser or parsed_answers)(copy),
                )
        except (ValidationError, GoogleError) as exc:
            return issue(
                copy, " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc)
            )
    if not roster or (roster.access.user is not None and not roster.access.user.is_active):
        return issue(
            copy,
            "Waiting for the department schedule file with this student ID and semester."
            if department_identity
            else "Link this verified Google email to a student account before loading the request.",
        )
    semester = Semester.objects.get(term=term)
    if not term.setup.published:
        return issue(copy, "Intake was not opened from CAP-SIS. Review this submission.")
    opening = semester.opens_at or copy.connection.opened_at
    endings = [d for d in (semester.closes_at, copy.connection.closed_at) if d]
    if (
        not copy.submitted_at
        or (opening and copy.submitted_at < opening)
        or (endings and copy.submitted_at > min(endings))
    ):
        return issue(
            copy, "This response is outside the collection dates or has an invalid submission date."
        )
    try:
        data = (answer_parser or parsed_answers)(copy)
        form = StudentRequestForm(
            data,
            term=term,
            allow_legacy_purpose=True,
            setup=SimpleNamespace(
                form_schema=copy.definition.get("schema", {}),
                request_types=copy.definition.get("request_types", []),
            ),
        )
        if not form.is_valid():
            return issue(copy, "Check the response fields: " + ", ".join(form.errors))
    except GoogleError as exc:
        return issue(copy, str(exc))
    row, created = Request.objects.get_or_create(
        term=term,
        student=roster.access.student,
        course=form.cleaned_data["course"],
        defaults={
            "requested_section": form.cleaned_data.get("requested_section"),
            "error_type": form.cleaned_data["error_type"],
            "has_petition": form.cleaned_data.get("has_petition", False),
            "submitted_at": copy.submitted_at,
        },
    )
    if created:
        StudentSubmission.objects.create(
            request=row,
            user=roster.access.user,
            reason=form.cleaned_data.get("reason", ""),
            answers=submission_answers(form, copy.definition.get("schema", {})),
        )
    else:
        previous_submission = StudentSubmission.objects.filter(request=row).first()
        previous_answers = (
            {a["id"]: a["value"] for a in previous_submission.answers}
            if previous_submission
            else {}
        )
        incoming_answers = {
            a["id"]: a["value"] for a in submission_answers(form, copy.definition.get("schema", {}))
        }
        changed = (
            row.requested_section_id
            != getattr(form.cleaned_data.get("requested_section"), "pk", None)
            or row.error_type != form.cleaned_data["error_type"]
            or row.has_petition != form.cleaned_data.get("has_petition", False)
            or (previous_submission.reason if previous_submission else "")
            != form.cleaned_data.get("reason", "")
            or previous_answers != incoming_answers
        )
        if changed:
            copy.request = row
            copy.save(update_fields=["request"])
            return issue(
                copy,
                "A request for this student/course already exists with different answers. "
                "Both source copies are preserved; review the new details.",
            )
    copy.request = row
    copy.state = "imported" if created else "duplicate"
    copy.issue = (
        ""
        if created
        else "The existing request for this student and course was kept. "
        "This Google response is still preserved."
    )
    copy.save(update_fields=["request", "state", "issue"])
    return created


def sync(connection, client=None):
    client = client or Client(connection.account)
    copied = loaded = 0
    try:
        remote = client.get(connection.form_id)
        verified = remote.get("settings", {}).get("emailCollectionType") == "VERIFIED"

        def normalized(items):
            result = []
            for item in items:
                q = item.get("questionItem", {}).get("question", {})
                choice = q.get("choiceQuestion", {})
                result.append(
                    {
                        "kind": "choice"
                        if "choiceQuestion" in q
                        else "text"
                        if "textQuestion" in q
                        else "unsupported",
                        "title": item.get("title", ""),
                        "description": item.get("description", ""),
                        "id": q.get("questionId"),
                        "required": bool(q.get("required")),
                        "choice": choice.get("type"),
                        "options": [o.get("value") for o in choice.get("options", [])],
                        "paragraph": bool(q.get("textQuestion", {}).get("paragraph")),
                    }
                )
            return result

        snapshot = {
            **connection.definition,
            "schema_matches": normalized(remote.get("items", []))
            == normalized(connection.definition.get("items", [])),
            "google_snapshot": {key: remote.get(key) for key in ("info", "items", "settings")},
        }
        page_token, seen = "", set()
        while True:
            page = client.page(connection.form_id, page_token)
            for response in page.get("responses", []):
                rid = response.get("responseId", "")
                if not isinstance(rid, str) or not 1 <= len(rid) <= 200:
                    raise GoogleError(
                        "A Google response is missing its identifier. Originals remain in Google."
                    )
                try:
                    stamp = parse_datetime(response.get("createTime", ""))
                except (ValueError, TypeError):
                    stamp = None
                email = str(response.get("respondentEmail", "")).strip().casefold()
                email_valid = len(email) <= 254
                try:
                    validate_email(email)
                except ValidationError:
                    email_valid = False
                row, created = GoogleFormResponse.objects.get_or_create(
                    connection=connection,
                    response_id=rid,
                    digest=digest(response),
                    defaults={
                        "payload": response,
                        "submitted_at": stamp if stamp and timezone.is_aware(stamp) else None,
                        "respondent_email": email if email_valid else "",
                        "email_verified": verified and email_valid,
                        "definition": snapshot,
                    },
                )
                copied += int(created)
                if created:
                    connection.copies.filter(response_id=rid, state="copied", pk__lt=row.pk).update(
                        state="superseded",
                        issue=(
                            "A newer version of this Google response was copied. "
                            "The original copy is retained."
                        ),
                    )
                loaded += int(load_copy(row))
            next_token = page.get("nextPageToken", "")
            if not next_token:
                break
            if next_token in seen:
                raise GoogleError(
                    "Google repeated a response page. Sync stopped safely; retry later."
                )
            seen.add(next_token)
            page_token = next_token
        connection.last_sync_at = timezone.now()
        connection.last_sync_error = ""
        connection.accepting = bool(
            remote.get("publishSettings", {}).get("publishState", {}).get("isAcceptingResponses")
        )
        connection.save(update_fields=["last_sync_at", "last_sync_error", "accepting"])
    except GoogleError as exc:
        connection.last_sync_error = str(exc)[:300]
        connection.save(update_fields=["last_sync_error"])
        raise
    return copied, loaded


@transaction.atomic
def set_accepting(connection, opening, actor, client=None, *, scheduled=False):
    from .services import record

    term = Term.objects.select_for_update().get(pk=connection.term_id)
    setup = SemesterSetup.objects.get(term=term)
    semester = Semester.objects.get(term=term)
    client = client or Client(connection.account)
    if not connection.form_id or not connection.account:
        raise GoogleError("Create the Google draft before opening the form.")
    if opening:
        if term.plans.exists() or not term.sections.exists() or not setup.request_types:
            raise GoogleError(
                "Add the semester's courses and sections before opening intake. A "
                "semester with a solution cannot be reopened here."
            )
        if connection.definition_digest != digest(definition(term)):
            raise GoogleError(
                "Send the latest saved questions and course choices to Google before "
                "opening intake."
            )
        if semester.opens_at and semester.opens_at > timezone.now():
            raise GoogleError(
                "The opening time has not arrived. Wait or change it in the form editor."
            )
        if semester.closes_at and semester.closes_at <= timezone.now():
            raise GoogleError("Update the closing time before reopening this Google form.")
        remote = client.get(connection.form_id)
        if remote.get("settings", {}).get("emailCollectionType") != "VERIFIED":
            raise GoogleError("Enable verified Google email collection before opening intake.")
    client.publish(connection.form_id, opening)
    connection.accepting = opening
    if opening:
        connection.opened_at = connection.opened_at or timezone.now()
        connection.closed_at = None
        setup.published = True
        setup.save(update_fields=["published"])
    else:
        connection.closed_at = timezone.now()
    connection.save(update_fields=["accepting", "opened_at", "closed_at"])
    semester.forms_open = opening
    if semester.automate_intake and not scheduled:
        semester.intake_paused = not opening
    semester.save(update_fields=["forms_open", "intake_paused"])
    record(actor, term, "google_form_open" if opening else "google_form_close")


def readiness(term):
    connection = getattr(term, "google_form", None)
    if not connection or not connection.form_id:
        return False, "Connect and create the Google form."
    if connection.accepting:
        return False, "Close the Google form before finding a solution."
    if (
        not connection.last_sync_at
        or connection.last_sync_error
        or (connection.closed_at and connection.last_sync_at < connection.closed_at)
    ):
        return False, "Sync Google responses successfully before finding a solution."
    if connection.copies.filter(state="copied").exists():
        return False, "Review copied Google responses that have not been loaded."
    return True, "Google responses copied and checked."

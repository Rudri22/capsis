"""Private synthetic fixture controller for verify_workflow.py; never print its JSON in CI."""

import json
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.contrib.auth.models import Group, User  # noqa: E402
from django.urls import NoReverseMatch, reverse  # noqa: E402

from accounts.roles import ADMIN, STAFF  # noqa: E402
from core.imports import HEADERS  # noqa: E402
from core.models import Course, Decision, Request, Section, Student, Term  # noqa: E402


def create():
    suffix = secrets.token_hex(4)
    subject = "SM" + "".join(chr(65 + int(c, 16)) for c in suffix[:6])
    course = f"{subject} 430"
    assert not Course.objects.filter(code=course).exists()
    code = str(secrets.randbelow(99999) + 800000)
    while Term.objects.filter(code=code).exists():
        code = str(secrets.randbelow(99999) + 800000)
    term = Term.objects.create(
        code=code,
        name=f"Synthetic browser workflow {suffix}",
        term_type="fall",
        is_active=True,
    )
    result = {"term_id": term.pk, "term_code": code, "term_name": term.name, "course": course}
    try:
        empty_code = str(secrets.randbelow(99999) + 900000)
        while Term.objects.filter(code=empty_code).exists():
            empty_code = str(secrets.randbelow(99999) + 900000)
        empty = Term.objects.create(
            code=empty_code,
            name=f"Empty workflow control {suffix}",
            term_type="fall",
        )
        result["empty_term_id"] = empty.pk
        try:
            result["reporting"] = {
                "overview": reverse("core:overview"),
                "export": reverse("core:export"),
            }
        except NoReverseMatch:
            result["reporting"] = None
        for role, key in ((ADMIN, "admin"), (STAFF, "staff")):
            password = secrets.token_urlsafe(24)
            user = User.objects.create_user(f"workflow-{key}-{suffix}", password=password)
            result[key] = {"id": user.pk, "username": user.username, "password": password}
            user.groups.add(Group.objects.get(name=role))
        pseudonyms = [f"S-WF-{suffix}-{n}" for n in range(3)]
        assert not Student.objects.filter(pseudonym__in=pseudonyms).exists()
        result["pseudonyms"] = pseudonyms
        result["headers"] = HEADERS
        return result
    except Exception:
        cleanup(result)
        raise


def verify(fixture):
    rows = list(Request.objects.filter(term_id=fixture["term_id"]).order_by("student__pseudonym"))
    assert len(rows) == 3
    assert Section.objects.filter(term_id=fixture["term_id"]).count() == 2
    for row, status, action in zip(
        rows,
        ("approved", "revised", "rejected"),
        ("approve", "revise", "reject"),
        strict=True,
    ):
        assert row.status == status, f"Unexpected saved status: {row.status}"
        decision = Decision.objects.get(request=row)
        assert decision.actor_id == fixture["staff"]["id"]
        assert decision.action == action
        assert (decision.previous_status, decision.new_status) == ("suggested", status)
        assert row.suggestions.count() == 2
        if status == "rejected":
            assert row.granted_section_id is None and decision.reason == "Synthetic rejection"
        else:
            assert decision.section_id == row.granted_section_id
            assert row.granted_section.number == ("1" if status == "approved" else "2")
    exports = 0
    if not fixture.get("core_only"):
        log = apps.get_model("core", "ExportLog")
        owned_logs = log.objects.filter(term_id=fixture["term_id"])
        assert owned_logs.count() == 4
        for role in ("admin", "staff"):
            for kind in ("csv", "xlsx"):
                entry = owned_logs.get(actor_id=fixture[role]["id"], file_format=kind)
                assert entry.row_count == 3
        assert not log.objects.filter(term_id=fixture["empty_term_id"]).exists()
        exports = owned_logs.count()
    return {
        "saved_requests": 3,
        "audit_entries": Decision.objects.filter(request__in=rows).count(),
        "export_entries": exports,
    }


def cleanup(fixture):
    # Exact owned term/user/pseudonym identities only; never flush a shared development database.
    terms = [fixture["term_id"]]
    if fixture.get("empty_term_id"):
        terms.append(fixture["empty_term_id"])
    for model in ("ImportHistory", "ExportLog"):
        try:
            receipt = apps.get_model("core", model)
        except LookupError:
            continue
        receipt.objects.filter(term_id__in=terms).delete()
    Term.objects.filter(pk__in=terms).delete()
    Student.objects.filter(pseudonym__in=fixture.get("pseudonyms", [])).delete()
    Course.objects.filter(code=fixture["course"]).delete()
    for role in ("admin", "staff"):
        if role in fixture:
            User.objects.filter(pk=fixture[role]["id"]).delete()


if __name__ == "__main__":
    operation = sys.argv[1]
    fixture = json.load(sys.stdin)
    if operation == "create":
        result = create()
    elif operation == "verify":
        result = verify(fixture)
    elif operation == "cleanup":
        cleanup(fixture)
        result = {"cleaned": True}
    else:
        raise ValueError("Unknown fixture operation")
    print(json.dumps(result))

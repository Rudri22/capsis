"""Verify SCRUM-19 against the running Docker stack using temporary synthetic records."""

import http.cookiejar
import os
import re
import secrets
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path


def csrf(html):
    match = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
    if not match:
        raise AssertionError("CSRF token missing from login/overview form")
    return match[1]


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    from django.contrib.auth.models import Group, User
    from django.utils import timezone

    from accounts.roles import ADMIN
    from core.models import Course, Request, Section, Student, Term

    base = "http://127.0.0.1:8000"
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    def get(path):
        with client.open(base + path, timeout=10) as response:
            return response.read().decode(), response.headers

    def post(path, data, htmx=False):
        headers = {"Referer": base + "/"}
        if htmx:
            headers["HX-Request"] = "true"
        body = urllib.parse.urlencode(data).encode()
        request = urllib.request.Request(base + path, data=body, headers=headers)
        with client.open(request, timeout=15) as response:
            return response.read().decode(), response.status

    suffix = secrets.token_hex(4)
    password = secrets.token_urlsafe(24)
    term = course = student = user = None
    try:
        user = User.objects.create_user(f"verify-{suffix}", password=password)
        user.groups.add(Group.objects.get(name=ADMIN))
        code = str(secrets.randbelow(900000) + 100000)
        while Term.objects.filter(code=code).exists():
            code = str(secrets.randbelow(900000) + 100000)
        term = Term.objects.create(code=code, name="Synthetic verification", term_type="fall")
        course = Course.objects.create(code=f"VERIFY-{suffix}", level=400)
        student = Student.objects.create(
            pseudonym=f"S-CI-{suffix}", major="CCE", class_code="E3", class_level=3
        )
        section = Section.objects.create(
            term=term, course=course, crn="VERIFY-1", number="1", days="MWF",
            start_minute=540, end_minute=590, capacity=30, room_capacity=40,
        )
        Section.objects.create(
            term=term, course=course, crn="VERIFY-2", number="2", days="TR",
            start_minute=660, end_minute=735, capacity=30, room_capacity=35,
        )
        petition = Request.objects.create(
            term=term, course=course, student=student, requested_section=section,
            error_type="capacity", submitted_at=timezone.now(),
        )
        html, _ = get("/login/")
        html, _ = post("/login/", {
            "username": user.username, "password": password,
            "csrfmiddlewaretoken": csrf(html), "next": "/",
        })
        progress, status = post("/engine/generate/", {
            "term": term.pk, "csrfmiddlewaretoken": csrf(html),
        }, htmx=True)
        assert status == 202, "The Docker flow must dispatch a real background job"
        poll = re.search(r'hx-get="([^"]+)"', progress)
        assert poll, "No live-progress endpoint returned"
        for _ in range(60):
            body, headers = get(poll[1])
            if headers.get("HX-Refresh") == "true":
                break
            assert "Suggestion generation failed" not in body, "Background job failed"
            time.sleep(1)
        else:
            raise AssertionError("Suggestion generation did not finish within 60 seconds")
        petition.refresh_from_db()
        options = list(petition.suggestions.order_by("rank"))
        assert petition.status == Request.Status.SUGGESTED
        assert len(options) == 2 and options[0].section_id == section.pk
        assert all(0 <= option.score <= 1 and 1 <= len(option.reasons) <= 3 for option in options)
        queue, _ = get("/review/")
        assert student.pseudonym in queue and "Requested section" in queue
        print("PASS: HTTP login -> Generate -> Celery -> live status -> ranked reasons in queue")
    finally:
        # These are exact records created above, never user/demo records from another run.
        if term:
            term.delete()
        for item in (student, course, user):
            if item:
                item.delete()


if __name__ == "__main__":
    main()

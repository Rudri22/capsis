"""Exercise SCRUM-20 through real HTTP, CSRF, sessions and the running database."""

import http.cookiejar
import os
import re
import secrets
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from verify_suggestions import csrf


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django

    django.setup()
    from django.contrib.auth.models import Group, User

    from accounts.roles import ADMIN
    from core.import_history import ImportHistory
    from core.models import Course, Request, Section, Student, Term

    base = os.environ.get("VERIFY_BASE_URL", "http://127.0.0.1:8000")
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    def get(path):
        with client.open(base + path, timeout=15) as response:
            return response.read()

    def post(path, data, upload=None):
        headers = {"Referer": base + "/"}
        if upload:
            boundary = secrets.token_hex(16)
            chunks = []
            for name, value in data.items():
                chunks.append(
                    f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="{name}"\r\n\r\n{value}\r\n'.encode()
                )
            filename, content = upload
            chunks.append(
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="{filename}"\r\nContent-Type: application/octet-stream'
                "\r\n\r\n".encode()
                + content
                + b"\r\n"
            )
            chunks.append(f"--{boundary}--\r\n".encode())
            body = b"".join(chunks)
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        else:
            body = urllib.parse.urlencode(data).encode()
        with client.open(
            urllib.request.Request(base + path, body, headers), timeout=15
        ) as response:
            return response.read().decode()

    suffix = secrets.token_hex(4)
    user = term = None
    pseudonym = f"S-CI-{suffix}"
    # A unique valid subject prevents touching any existing course.
    subject = "CI" + "".join(chr(65 + int(char, 16)) for char in suffix[:6])
    code = f"{subject} 430"
    try:
        password = secrets.token_urlsafe(24)
        user = User.objects.create_user(f"upload-{suffix}", password=password)
        user.groups.add(Group.objects.get(name=ADMIN))
        term_code = str(secrets.randbelow(900000) + 100000)
        while Term.objects.filter(code=term_code).exists():
            term_code = str(secrets.randbelow(900000) + 100000)
        term = Term.objects.create(code=term_code, name="Synthetic upload check", term_type="fall")
        html = get("/login/").decode()
        post(
            "/login/",
            {"username": user.username, "password": password, "csrfmiddlewaretoken": csrf(html)},
        )
        html = get("/upload/").decode()
        # Both downloads are verified; CSV then XLSX exercise both parsers through HTTP.
        for kind, extension in (("sections", "csv"), ("requests", "xlsx")):
            template = get(f"/upload/templates/{kind}.{extension}?term={term.pk}")
            if extension == "csv":
                template = template.replace(b"EECE 430", code.encode())
            else:
                import io

                from openpyxl import load_workbook

                book = load_workbook(io.BytesIO(template))
                book.active["A2"] = pseudonym
                book.active["D2"] = code
                output = io.BytesIO()
                book.save(output)
                book.close()
                template = output.getvalue()
            html = post(
                "/upload/",
                {"csrfmiddlewaretoken": csrf(html), "term": term.pk, "kind": kind},
                (f"demo.{extension}", template),
            )
            assert "Nothing has been saved yet" in html
            model = Section if kind == "sections" else Request
            assert not model.objects.filter(term=term).exists()
            token = re.search(r'name="token" value="([^"]+)"', html)
            assert token
            html = post(
                "/upload/",
                {"csrfmiddlewaretoken": csrf(html), "action": "confirm", "token": token[1]},
            )
            assert model.objects.filter(term=term).count() == 1
        bad = get(f"/upload/templates/sections.csv?term={term.pk}").replace(b"09:00", b"invalid")
        html = post(
            "/upload/",
            {"csrfmiddlewaretoken": csrf(html), "term": term.pk, "kind": "sections"},
            ("bad.csv", bad),
        )
        assert "start_time:" in html and 'name="token"' not in html
        assert Section.objects.filter(term=term).count() == 1
        print("PASS: HTTP templates -> CSV/XLSX preview -> confirm -> saved rows; bad rows blocked")
    finally:
        if term:
            ImportHistory.objects.filter(term=term).delete()  # this run's synthetic receipts only
            term.delete()
        Student.objects.filter(pseudonym=pseudonym).delete()
        Course.objects.filter(code=code).delete()
        if user:
            user.delete()


if __name__ == "__main__":
    main()

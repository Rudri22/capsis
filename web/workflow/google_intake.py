"""Custom Google-hosted form, signed configuration bridge and immutable imports."""

import hashlib
import hmac
import io
import json
import re
import secrets
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django import forms
from django.db import transaction
from django.http import QueryDict
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .google_client import GoogleError, digest, read_private, save_private
from .google_forms import load_copy
from .google_intake_models import GoogleIntakeResponse
from .intake_defaults import NEW_QUESTIONS
from .intake_inventory import section_options
from .setup_forms import StudentRequestForm

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "integrations" / "google-student-form"


def definition(term, *, accepting=False, setup=None):
    if setup is None:
        setup = term.setup
    form = StudentRequestForm(term=term, setup=setup)
    fields = []
    for name, field in form.fields.items():
        multiple = isinstance(field, (forms.MultipleChoiceField, forms.ModelMultipleChoiceField))
        choices = (
            [[str(k), str(v)] for k, v in field.choices if str(k)]
            if hasattr(field, "choices") and name != "current_schedule"
            else None
        )
        if isinstance(field, forms.BooleanField):
            choices = [["", "No"], ["on", "Yes"]]
        help_text = str(field.help_text)
        if name == "mobile_number" and help_text == NEW_QUESTIONS["mobile_number"][1]:
            help_text = "Choose your country or region and enter your mobile number."
        fields.append(
            {
                "name": name,
                "label": str(field.label),
                "required": field.required,
                "multiple": multiple,
                "choices": choices,
                "kind": "long_text" if isinstance(field.widget, forms.Textarea) else "text",
                "max_length": getattr(field, "max_length", None),
                "help_text": help_text,
            }
        )
    semester = term.workflow
    result = {
        "term": term.code,
        "term_name": term.name,
        "title": setup.form_title,
        "instructions": setup.instructions,
        "schema": setup.form_schema,
        "request_types": setup.request_types,
        "fields": fields,
        "groups": [
            {"title": title, "keys": [f.name for f in group]}
            for title, group in form.question_groups
            if group
        ],
        "sections": [
            s
            for s in section_options(term)
            if not setup.form_schema.get("department_schedules") or s["code"].startswith("EECE ")
        ],
        "email_domains": ["mail.aub.edu", "aub.edu.lb"],
        "accepting": accepting,
        "opens_at": semester.opens_at.isoformat() if semester.opens_at else None,
        "closes_at": semester.closes_at.isoformat() if semester.closes_at else None,
    }
    # Opening/closing does not invalidate an already filled, otherwise unchanged form.
    result["version"] = digest({k: v for k, v in result.items() if k != "accepting"})
    return result


def secret_for(term):
    name = f"custom-intake-{term.pk}.json"
    config = read_private(name)
    if not config.get("secret"):
        config = {"secret": secrets.token_hex(32)}
        save_private(name, config)
    return config["secret"]


def html(term, *, preview=False, toolbar="", preview_setup=None):
    page = (SOURCE / "Index.html").read_text(encoding="utf-8")
    css = (ROOT / "web/static/css/intake-editor.css").read_text(encoding="utf-8")
    js = "\n".join(
        (ROOT / f"web/static/js/{name}.js").read_text(encoding="utf-8")
        for name in ("student-intake", "intake-steps")
    )
    calling_codes = json.loads((SOURCE / "calling-codes.json").read_text(encoding="utf-8"))
    page = (
        page.replace("/*__FORM_CSS__*/", css)
        .replace("/*__FORM_JS__*/", js)
        .replace(
            "/*__CALLING_CODES__*/", json.dumps(calling_codes["regions"], separators=(",", ":"))
        )
    )
    page = page.replace("<!-- staff-preview-toolbar -->", toolbar if preview else "", 1)
    if preview:
        config = json.dumps(definition(term, setup=preview_setup), ensure_ascii=True).replace(
            "<", "\\u003c"
        )
        page = page.replace("<?= term ?>", term.code)
        page = page.replace(
            "<script>", f"<script>window.CAPSIS_PREVIEW_CONFIG={config};</script><script>", 1
        )
    return page


def bundle(term):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in ("Code.gs", "Rules.gs", "appsscript.json"):
            archive.writestr(name, (SOURCE / name).read_text(encoding="utf-8"))
        form_source = html(term)
        archive.writestr("Index.html", form_source)
        archive.writestr("Index-source.txt", form_source)
        archive.writestr(
            "form-definition.json",
            json.dumps(definition(term), ensure_ascii=False, indent=2) + "\n",
        )
        archive.writestr(
            "Bootstrap.gs",
            "const BOOTSTRAP = "
            + json.dumps({"term": term.code, "secret": secret_for(term)})
            + ";\n",
        )
        archive.writestr("README.md", (SOURCE / "README.md").read_text(encoding="utf-8"))
    return out.getvalue()


def build_public_site(term, directory):
    """Build the cookie-independent student frontend for the separate Sites checkout."""
    from pathlib import Path

    page = html(term).replace(
        "const TERM = '<?= term ?>';",
        "const TERM = new URLSearchParams(location.search).get('term') || '';\n"
        "window.CAPSIS_PUBLIC_TRANSPORT = true;",
    )
    handler = (SOURCE / "student-gateway.mjs").read_text(encoding="utf-8")
    worker = Path(directory) / "worker" / "index.js"
    worker.parent.mkdir(parents=True, exist_ok=True)
    worker.write_text(
        "const FORM_HTML = "
        + json.dumps(page)
        + ";\nconst UPSTREAM = "
        + json.dumps(validate_url(term.google_intake.deployment_url))
        + ";\n"
        + handler
        + "\nexport default createGateway(FORM_HTML, UPSTREAM);\n",
        encoding="utf-8",
    )
    return worker


def validate_url(url):
    if not re.fullmatch(r"https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec", url):
        raise GoogleError("Use the deployed Google Apps Script web app URL ending in /exec.")
    return url


class GoogleRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urlsplit(newurl)
        if (
            parts.scheme != "https"
            or parts.hostname not in ("script.google.com", "script.googleusercontent.com")
            or parts.username
            or parts.password
            or parts.port not in (None, 443)
        ):
            raise GoogleError(
                "Google redirected outside the form service. Check deployment access."
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def bridge(connection, action, data):
    body = {
        "action": action,
        "term": connection.term.code,
        "timestamp": int(time.time()),
        "nonce": secrets.token_hex(24),
        "data": json.dumps(data, separators=(",", ":")),
    }
    signed = "\n".join(str(body[k]) for k in ("timestamp", "nonce", "action", "term", "data"))
    body["signature"] = hmac.new(
        secret_for(connection.term).encode(), signed.encode(), hashlib.sha256
    ).hexdigest()
    try:
        req = Request(
            validate_url(connection.deployment_url),
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with build_opener(GoogleRedirect()).open(req, timeout=45) as response:
            raw = response.read(8 * 1024 * 1024 + 1)
        if len(raw) > 8 * 1024 * 1024:
            raise GoogleError("The Google response is too large. Originals remain in Google.")
        result = json.loads(raw)
        if action == "configure" and isinstance(result, dict) and not result.get("ok"):
            if result.get("error_code") == "INDEX_MISSING":
                raise GoogleError(
                    "In Apps Script, add an HTML file named Index. Paste in Index-source.txt "
                    "from the ZIP, deploy a new version, and try again."
                )
            if result.get("error_code") == "INDEX_INVALID":
                raise GoogleError(
                    "Replace the contents of Index.html with Index-source.txt from the ZIP. "
                    "Deploy a new version and try again."
                )
        if not isinstance(result, dict) or not result.get("ok"):
            raise GoogleError(
                "Google could not complete this action. Check the deployment and pairing file."
            )
        return result
    except (HTTPError, URLError, ValueError, OSError) as exc:
        if isinstance(exc, GoogleError):
            raise
        raise GoogleError(
            "Could not reach the Google-hosted form. Originals remain in Google."
        ) from exc


def configure(connection, *, accepting=None):
    opening = connection.accepting if accepting is None else accepting
    config = definition(connection.term, accepting=opening)
    result = bridge(connection, "configure", config)
    if result.get("version") != config["version"]:
        raise GoogleError("Google did not confirm the saved form version.")
    connection.definition_digest = config["version"]
    connection.spreadsheet_id = result["spreadsheet"]
    connection.accepting = opening
    connection.save(update_fields=["definition_digest", "spreadsheet_id", "accepting"])


def parse_copy(copy):
    data = copy.payload.get("answers")
    if not isinstance(data, dict):
        raise GoogleError("Invalid copied answers. Review the Google source record.")
    result = QueryDict(mutable=True)
    for key, value in data.items():
        if (
            not isinstance(key, str)
            or not isinstance(value, (str, list))
            or (isinstance(value, list) and not all(isinstance(v, str) for v in value))
        ):
            raise GoogleError("Invalid copied answer types.")
        result.setlist(key, value if isinstance(value, list) else [value])
    return result


def sync(connection):
    from .department_schedules import identity_for

    copied = loaded = 0
    try:
        # Bound each job; cursor permits the next run to continue a large backlog.
        for _ in range(20):
            result = bridge(connection, "responses", {"row": connection.next_row})
            records, next_row = result.get("records"), result.get("next_row")
            if (
                not isinstance(records, list)
                or len(records) > 100
                or not isinstance(next_row, int)
                or not connection.next_row <= next_row <= connection.next_row + 100
            ):
                raise GoogleError("Google returned an invalid ledger cursor.")
            with transaction.atomic():
                for record in records:
                    if (
                        not isinstance(record, dict)
                        or record.get("term") != connection.term.code
                        or not re.fullmatch(r"[a-fA-F0-9-]{36}", str(record.get("id", "")))
                    ):
                        raise GoogleError(
                            "Review an invalid Google ledger record before continuing."
                        )
                    stamp = parse_datetime(str(record.get("submitted_at", "")))
                    if stamp and timezone.is_naive(stamp):
                        stamp = None
                    copy, created = GoogleIntakeResponse.objects.get_or_create(
                        connection=connection,
                        response_id=record["id"],
                        digest=digest(record),
                        defaults={
                            "payload": record,
                            "submitted_at": stamp,
                            "respondent_email": record.get("email", ""),
                            "email_verified": record.get("email_verified") is True,
                            "definition": {
                                "schema": record.get("schema", {}),
                                "request_types": record.get("request_types", []),
                            },
                        },
                    )
                    copied += created
                    loaded += load_copy(
                        copy,
                        response_model=GoogleIntakeResponse,
                        answer_parser=parse_copy,
                        identity_resolver=identity_for,
                    )
                # Overlapping workers may re-copy a page but must never rewind.
                saved = type(connection).objects.select_for_update().get(pk=connection.pk)
                connection.next_row = max(saved.next_row, next_row)
                connection.last_sync_at = timezone.now()
                connection.last_sync_error = ""
                connection.save(update_fields=["next_row", "last_sync_at", "last_sync_error"])
            if not result.get("more"):
                break
        else:
            raise GoogleError("More Google responses remain. Sync again before finding a solution.")
    except GoogleError as exc:
        connection.last_sync_error = str(exc)[:300]
        connection.save(update_fields=["last_sync_error"])
        raise
    return copied, loaded


def set_accepting(connection, opening, actor):
    from .services import record

    term = connection.term
    semester = term.workflow
    if opening and (
        term.plans.exists() or not term.sections.exists() or not term.setup.request_types
    ):
        raise GoogleError(
            "Add courses and request types first. A semester with a solution cannot reopen."
        )
    if opening and (
        (semester.opens_at and semester.opens_at > timezone.now())
        or (semester.closes_at and semester.closes_at <= timezone.now())
    ):
        raise GoogleError("Check the semester opening and closing dates.")
    configure(connection, accepting=opening)
    if opening:
        connection.opened_at = connection.opened_at or timezone.now()
        connection.closed_at = None
        term.setup.published = True
        term.setup.save(update_fields=["published"])
    else:
        connection.closed_at = timezone.now()
    connection.save(update_fields=["opened_at", "closed_at"])
    semester.forms_open = opening
    if semester.automate_intake:
        semester.intake_paused = not opening
    semester.save(update_fields=["forms_open", "intake_paused"])
    record(actor, term, "custom_google_open" if opening else "custom_google_close")


def readiness(term):
    connection = getattr(term, "google_intake", None)
    if not connection or not connection.deployment_url:
        return False, "Connect the Google-hosted student form."
    if connection.accepting:
        return False, "Close the student form before finding a solution."
    if (
        not connection.last_sync_at
        or connection.last_sync_error
        or (connection.closed_at and connection.last_sync_at < connection.closed_at)
    ):
        return False, "Sync student responses successfully before finding a solution."
    if connection.copies.filter(state="copied").exists():
        return False, "Review the student responses that have not been loaded."
    return True, "Student responses copied and checked."

"""Small, fixed-endpoint Google Forms OAuth client. No response deletion API exists here."""

import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

SCOPES = {
    "openid",
    "email",
    "https://www.googleapis.com/auth/forms.body",
    "https://www.googleapis.com/auth/forms.responses.readonly",
}
API = "https://forms.googleapis.com/v1/"
TOKEN = "https://oauth2.googleapis.com/token"
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"


class GoogleError(ValueError):
    pass


def private_path(name):
    folder = Path(settings.MEDIA_ROOT) / "integrations" / "google-forms"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder / name


def save_private(name, value):
    path = private_path(name)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".google-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream)
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read_private(name):
    path = private_path(name)
    if not path.exists():
        return {}
    if path.stat().st_size > 65536:
        raise GoogleError("Reconnect the Google Forms account.")
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(result, dict):
            raise GoogleError("Reconnect the Google Forms account.")
        return result
    except (ValueError, OSError) as exc:
        raise GoogleError("Reconnect the Google Forms account.") from exc


def configuration():
    values = read_private("client.json")
    return {
        "client_id": settings.GOOGLE_FORMS_CLIENT_ID or values.get("client_id", ""),
        "client_secret": settings.GOOGLE_FORMS_CLIENT_SECRET or values.get("client_secret", ""),
        "redirect_uri": settings.GOOGLE_FORMS_REDIRECT_URI,
    }


def configured():
    c = configuration()
    return bool(c["client_id"] and c["client_secret"])


def upload_configuration(raw):
    if len(raw) > 65536:
        raise GoogleError("Choose Google's OAuth client JSON file (up to 64 KB).")
    try:
        web = json.loads(raw.decode("utf-8-sig"))["web"]
        client_id, secret = web["client_id"], web["client_secret"]
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.apps\.googleusercontent\.com", client_id):
            raise ValueError
        if not isinstance(secret, str) or not 10 <= len(secret) <= 512:
            raise ValueError
        if settings.GOOGLE_FORMS_REDIRECT_URI not in web.get("redirect_uris", []):
            raise GoogleError("Add the callback URL shown on this page to the Google OAuth client.")
    except GoogleError:
        raise
    except (ValueError, KeyError, TypeError, UnicodeDecodeError) as exc:
        raise GoogleError(
            "Use the downloaded Web application OAuth client JSON from Google Cloud."
        ) from exc
    save_private("client.json", {"client_id": client_id, "client_secret": secret})


def http_json(url, *, method="GET", payload=None, token=None, encoded=False):
    headers = {"Accept": "application/json"}
    data = None
    if payload is not None:
        data = urlencode(payload).encode() if encoded else json.dumps(payload).encode()
        headers["Content-Type"] = (
            "application/x-www-form-urlencoded" if encoded else "application/json"
        )
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urlopen(Request(url, data=data, headers=headers, method=method), timeout=20) as result:
            raw = result.read(5 * 1024 * 1024 + 1)
        if len(raw) > 5 * 1024 * 1024:
            raise GoogleError("Google returned too much data. Originals remain in Google Forms.")
        return json.loads(raw)
    except HTTPError as exc:
        message = {
            401: "Google authorization expired. Reconnect Google Forms.",
            403: (
                "Google denied access. Check the account permissions and "
                "enable the Google Forms API."
            ),
            404: "Google could not find this form for the connected account.",
            429: "Google's request limit was reached. Sync will retry later.",
        }.get(exc.code, "Google could not complete the request. Check the connection and retry.")
        if url == TOKEN and exc.code in (400, 401):
            message = "Google authorization is no longer valid. Reconnect the Google account."
        raise GoogleError(message) from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        if isinstance(exc, GoogleError):
            raise
        raise GoogleError(
            "Could not reach Google. Saved Google responses have not been deleted."
        ) from exc


def exchange(code, verifier):
    c = configuration()
    return http_json(
        TOKEN,
        method="POST",
        encoded=True,
        payload={**c, "grant_type": "authorization_code", "code": code, "code_verifier": verifier},
    )


def token_for(account):
    if not account.user.is_active or not account.user.has_perm("core.upload_data"):
        raise GoogleError(
            "The Google connection owner no longer has department access. Reconnect "
            "an authorized account."
        )
    saved = read_private(f"account-{account.pk}.json")
    if saved.get("subject") != account.google_subject or not saved.get("refresh_token"):
        raise GoogleError("Reconnect this Google Forms account.")
    if saved.get("expires_at", 0) < time.time() + 60:
        c = configuration()
        fresh = http_json(
            TOKEN,
            method="POST",
            encoded=True,
            payload={
                "client_id": c["client_id"],
                "client_secret": c["client_secret"],
                "refresh_token": saved["refresh_token"],
                "grant_type": "refresh_token",
            },
        )
        saved.update(
            access_token=fresh["access_token"],
            expires_at=time.time() + int(fresh.get("expires_in", 3600)),
        )
        save_private(f"account-{account.pk}.json", saved)
    return saved["access_token"]


def valid_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{10,200}", value):
        raise GoogleError("Use Google's editor form ID, not the published responder ID.")
    return value


class Client:
    def __init__(self, account):
        self.account = account

    def call(self, path, *, method="GET", payload=None):
        return http_json(API + path, method=method, payload=payload, token=token_for(self.account))

    def create(self, title):
        return self.call("forms", method="POST", payload={"info": {"title": title}})

    def get(self, form_id):
        return self.call("forms/" + valid_id(form_id))

    def page(self, form_id, page_token="", size=100):
        query = urlencode({"pageSize": size, "pageToken": page_token})
        return self.call("forms/" + valid_id(form_id) + "/responses?" + query)

    def update(self, form_id, payload):
        return self.call(
            "forms/" + valid_id(form_id) + ":batchUpdate", method="POST", payload=payload
        )

    def publish(self, form_id, accepting, *, published=True):
        return self.call(
            "forms/" + valid_id(form_id) + ":setPublishSettings",
            method="POST",
            payload={
                "publishSettings": {
                    "publishState": {
                        "isPublished": bool(published),
                        "isAcceptingResponses": bool(accepting),
                    }
                }
            },
        )


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

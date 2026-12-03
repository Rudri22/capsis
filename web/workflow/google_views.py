"""Staff Google connection, consent callback and semester-level form controls."""

import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from accounts.decorators import permission_needed
from core.models import Term

from . import google_client as google
from . import google_forms, services
from .google_models import (
    GoogleFormConnection,
    GoogleFormResponse,
    GoogleFormsAccount,
    GoogleStudentIdentity,
)
from .models import Semester
from .setup_views import guard, mutable


class CredentialsForm(forms.Form):
    file = forms.FileField(label="Google OAuth client JSON")

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > 65536:
            raise forms.ValidationError("Choose the OAuth client JSON file, up to 64 KB.")
        return upload


def here(term):
    return reverse("workflow:google_form", args=[term.pk])


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def account_settings(request):
    term_id = request.GET.get("term", "")
    if term_id and (not term_id.isascii() or not term_id.isdecimal() or len(term_id) > 18):
        raise PermissionDenied
    term = get_object_or_404(Term, pk=term_id) if term_id else None
    if term:
        guard(term)
    form = CredentialsForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            if GoogleFormsAccount.objects.exists() and google.configured():
                raise google.GoogleError(
                    "A Google account is already connected. Keep its existing OAuth "
                    "client configuration."
                )
            google.upload_configuration(form.cleaned_data["file"].read(65537))
            messages.success(
                request, "Google OAuth client saved privately. Connect the Google account next."
            )
            return redirect(
                reverse("workflow:google_settings") + (f"?term={term.pk}" if term else "")
            )
        except google.GoogleError as exc:
            form.add_error(None, str(exc))
    return render(
        request,
        "workflow/google_settings.html",
        {
            "form": form,
            "configured": google.configured(),
            "callback": settings.GOOGLE_FORMS_REDIRECT_URI,
            "account": GoogleFormsAccount.objects.filter(user=request.user).first(),
            "term": term,
        },
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def connect(request):
    if not google.configured():
        return redirect("workflow:google_settings")
    term = request.GET.get("term", "")
    if term:
        if not term.isascii() or not term.isdecimal() or len(term) > 18:
            raise PermissionDenied
        guard(get_object_or_404(Term, pk=term))
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    request.session["google_forms_oauth"] = {
        "state": state,
        "verifier": verifier,
        "at": time.time(),
        "term": term,
    }
    c = google.configuration()
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    return redirect(
        google.AUTH
        + "?"
        + urlencode(
            {
                "client_id": c["client_id"],
                "redirect_uri": c["redirect_uri"],
                "response_type": "code",
                "scope": " ".join(sorted(google.SCOPES)),
                "state": state,
                "access_type": "offline",
                "prompt": "consent",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )
    )


@permission_needed("core.upload_data")
@require_GET
@never_cache
def callback(request):
    pending = request.session.get("google_forms_oauth", {})
    if (
        not pending
        or not secrets.compare_digest(request.GET.get("state", ""), pending.get("state", ""))
        or time.time() - pending.get("at", 0) > 600
    ):
        raise PermissionDenied(
            "Google connection expired. Start the connection again from CAP-SIS."
        )
    del request.session["google_forms_oauth"]
    try:
        if request.GET.get("error") or not request.GET.get("code"):
            raise google.GoogleError("Google connection was cancelled. No form was published.")
        tokens = google.exchange(request.GET["code"], pending["verifier"])
        required = {s for s in google.SCOPES if "/auth/forms." in s}
        if not required.issubset(set(tokens.get("scope", "").split())) or not tokens.get(
            "refresh_token"
        ):
            raise google.GoogleError(
                "Google Forms access was not fully granted. Connect again and approve "
                "the Forms permissions."
            )
        identity = google.http_json(
            "https://openidconnect.googleapis.com/v1/userinfo", token=tokens["access_token"]
        )
        if not identity.get("email_verified") or not identity.get("sub"):
            raise google.GoogleError("Google did not verify the connected account.")
        with transaction.atomic():
            account = (
                GoogleFormsAccount.objects.select_for_update().filter(user=request.user).first()
            )
            if (
                account
                and account.google_subject != identity["sub"]
                and account.googleformconnection_set.exists()
            ):
                raise google.GoogleError(
                    "Reconnect the same Google account that owns the linked forms."
                )
            account, _ = GoogleFormsAccount.objects.update_or_create(
                user=request.user,
                defaults={"google_subject": identity["sub"], "email": identity["email"]},
            )
            google.save_private(
                f"account-{account.pk}.json",
                {
                    "subject": identity["sub"],
                    "access_token": tokens["access_token"],
                    "refresh_token": tokens["refresh_token"],
                    "expires_at": time.time() + int(tokens.get("expires_in", 3600)),
                },
            )
        messages.success(
            request,
            "Google Forms connected. You can create a closed Google draft for your semester.",
        )
    except google.GoogleError as exc:
        messages.error(request, str(exc))
    return redirect(
        reverse("workflow:google_form", args=[pending["term"]])
        if pending.get("term")
        else reverse("workflow:google_settings")
    )


class IdentityForm(forms.Form):
    student = forms.ModelChoiceField(queryset=None, label="Verified student account")
    evidence = forms.CharField(
        min_length=10, max_length=1000, label="How was this Google account verified?"
    )

    def __init__(self, *args, term, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = term.student_roster.select_related("access__student")


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request, pk):
    term = get_object_or_404(Term, pk=pk)
    setup = guard(term)
    if services.setup_locked(term):
        if request.method == "POST" and request.POST.get("action") in {
            "use_google",
            "create",
            "recover",
            "reset_creation",
            "push",
        }:
            raise PermissionDenied("Semester setup is complete and locked.")
        if request.method == "GET" and setup.intake_provider != "google":
            return redirect("workflow:semester_settings_hub", pk=pk)
    connection = GoogleFormConnection.objects.filter(term=term).first()
    account = GoogleFormsAccount.objects.filter(user=request.user).first()
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "use_google":
                with transaction.atomic():
                    Term.objects.select_for_update().get(pk=pk)
                    semester = Semester.objects.get(term=term)
                    mutable(term, semester)
                    previous = getattr(term, "google_intake", None)
                    if previous and previous.accepting:
                        raise google.GoogleError(
                            "Close the previous student form before switching."
                        )
                    setup.intake_provider = "google"
                    setup.save(update_fields=["intake_provider"])
                    GoogleFormConnection.objects.get_or_create(
                        term=term, defaults={"account": account}
                    )
                    services.record(request.user, term, "google_intake_selected")
                messages.success(
                    request,
                    "Google Forms selected. The website's hosted student submission "
                    "endpoint is disabled for this semester.",
                )
            else:
                if setup.intake_provider != "google" or not connection:
                    raise google.GoogleError("Select Google Forms for this semester first.")
                if not connection.account:
                    if not account:
                        raise google.GoogleError("Connect the department's Google account first.")
                    connection.account = account
                    connection.save(update_fields=["account"])
                client = google.Client(connection.account)
                if action == "create":
                    with transaction.atomic():
                        Term.objects.select_for_update().get(pk=pk)
                        connection.refresh_from_db()
                        if connection.form_id or connection.creation_pending:
                            raise google.GoogleError(
                                "A draft already exists or creation needs checking. "
                                "Use the recovery option below."
                            )
                        connection.creation_pending = True
                        connection.save(update_fields=["creation_pending"])
                    remote = client.create(google_forms.definition(term)["title"])
                    connection.form_id = google.valid_id(remote["formId"])
                    connection.creation_pending = False
                    connection.save(update_fields=["form_id", "creation_pending"])
                    client.publish(connection.form_id, False, published=False)
                    google_forms.push(connection, client)
                    messages.success(
                        request,
                        "Google draft created with your questions. It is closed and unpublished.",
                    )
                elif action == "recover":
                    if connection.form_id:
                        raise google.GoogleError("This semester is already linked to a form.")
                    form_id = google.valid_id(request.POST.get("form_id", "").strip())
                    remote = client.get(form_id)
                    if remote.get("info", {}).get("title") != google_forms.definition(term)[
                        "title"
                    ] or client.page(form_id, size=1).get("responses"):
                        raise google.GoogleError(
                            "Recovery requires the empty CAP-SIS draft with this semester's title."
                        )
                    if (
                        remote.get("publishSettings", {})
                        .get("publishState", {})
                        .get("isAcceptingResponses")
                    ):
                        raise google.GoogleError("Close this draft in Google before recovering it.")
                    connection.form_id = form_id
                    connection.creation_pending = False
                    connection.save(update_fields=["form_id", "creation_pending"])
                    google_forms.push(connection, client)
                    messages.success(request, "Google draft recovered.")
                elif action == "reset_creation":
                    if connection.form_id or request.POST.get("checked_google") != "on":
                        raise google.GoogleError(
                            "Check Google Drive for an existing draft before resetting creation."
                        )
                    connection.creation_pending = False
                    connection.save(update_fields=["creation_pending"])
                elif action == "push":
                    google_forms.push(connection, client)
                    messages.success(
                        request, "Saved CAP-SIS questions sent to the closed Google form."
                    )
                elif action in ("open", "close"):
                    google_forms.set_accepting(connection, action == "open", request.user, client)
                    messages.success(
                        request,
                        "Google form opened."
                        if action == "open"
                        else "Google form closed. Originals remain in Google.",
                    )
                elif action == "sync":
                    copied, loaded = google_forms.sync(connection, client)
                    messages.success(
                        request,
                        f"{copied} new response copies saved; {loaded} requests "
                        f"loaded. Google originals are unchanged.",
                    )
                elif action == "identity":
                    row = get_object_or_404(
                        GoogleFormResponse, connection=connection, pk=request.POST.get("copy")
                    )
                    form = IdentityForm(request.POST, term=term)
                    if not row.email_verified or not form.is_valid():
                        raise google.GoogleError(
                            "Choose the student's verified account and record how "
                            "this Google email was verified."
                        )
                    with transaction.atomic():
                        Term.objects.select_for_update().get(pk=pk)
                        link, _ = GoogleStudentIdentity.objects.get_or_create(
                            term=term,
                            email=row.respondent_email,
                            defaults={
                                "roster": form.cleaned_data["student"],
                                "verified_by": request.user,
                                "evidence": form.cleaned_data["evidence"],
                            },
                        )
                        if link.roster_id != form.cleaned_data["student"].pk:
                            raise google.GoogleError(
                                "This Google email is already linked to a different "
                                "student. Review the existing identity link."
                            )
                        services.record(request.user, term, "google_identity_verified", copy=row.pk)
                    for pending in connection.copies.filter(
                        state="copied", respondent_email=row.respondent_email
                    ).order_by("-pk"):
                        google_forms.load_copy(pending)
                    messages.success(
                        request,
                        "Student identity link saved. Valid response copies were "
                        "checked for loading.",
                    )
                elif action == "record_only":
                    row = get_object_or_404(
                        GoogleFormResponse,
                        connection=connection,
                        pk=request.POST.get("copy"),
                        state="copied",
                    )
                    evidence = request.POST.get("evidence", "").strip()
                    if not 10 <= len(evidence) <= 1000:
                        raise google.GoogleError(
                            "Record why this copy should remain a source record "
                            "without loading a request."
                        )
                    row.state = "reviewed"
                    row.issue = ("Kept as source record: " + evidence)[:300]
                    row.save(update_fields=["state", "issue"])
                    services.record(
                        request.user,
                        term,
                        "google_copy_record_only",
                        copy=row.pk,
                        evidence=evidence,
                    )
                    messages.success(
                        request, "Source copy retained. No student request was created or changed."
                    )
                else:
                    raise google.GoogleError("Unknown Google Forms action.")
            return redirect(here(term))
        except (google.GoogleError, ValueError) as exc:
            messages.error(request, str(exc))
    page = Paginator(connection.copies.all() if connection else [], 20).get_page(
        request.GET.get("page")
    )
    for row in page:
        row.details = [
            {
                "label": item["title"],
                "answer": ", ".join(
                    google_forms.text_values(
                        row.payload, item["questionItem"]["question"]["questionId"]
                    )
                ),
            }
            for item in row.definition.get("items", [])
            if "questionItem" in item
        ]
    return render(
        request,
        "workflow/google_form.html",
        {
            "term": term,
            "setup": setup,
            "connection": connection,
            "account": account,
            "configured": google.configured(),
            "page": page,
            "identity_form": IdentityForm(term=term),
            "pending_count": connection.copies.filter(state="copied").count() if connection else 0,
            "previous_source_count": (
                term.google_intake.copies.count() if hasattr(term, "google_intake") else 0
            ),
            "changed": bool(
                connection
                and connection.form_id
                and connection.definition_digest != google.digest(google_forms.definition(term))
            ),
        },
    )

import hashlib
import json
import re
import secrets
from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from accounts.decorators import permission_needed
from core.models import Term

from .resis import MAX_SNAPSHOT_BYTES, ResisError, receive
from .resis_models import ResisConnection


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


@permission_needed("core.upload_data")
@require_http_methods(["GET", "POST"])
@never_cache
def workspace(request, pk):
    term = get_object_or_404(Term, pk=pk)
    connection = ResisConnection.objects.filter(term=term).first()
    pairing = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action in ("pair", "auto_pair"):
            pairing = secrets.token_urlsafe(32)
            connection, _ = ResisConnection.objects.update_or_create(
                term=term,
                defaults={
                    "owner": request.user,
                    "enabled": False,
                    "token_hash": "",
                    "pairing_hash": digest(pairing),
                    "pairing_expires": timezone.now() + timedelta(minutes=10),
                },
            )
            if action == "auto_pair":
                return JsonResponse({"code": pairing})
        elif action == "disconnect" and connection:
            connection.enabled = False
            connection.token_hash = connection.pairing_hash = ""
            connection.save()
            messages.success(request, "RESIS connector disconnected.")
            return redirect("workflow:resis", pk=pk)
        elif action == "upload":
            try:
                uploaded = request.FILES.get("snapshot")
                if not uploaded or uploaded.size > MAX_SNAPSHOT_BYTES:
                    raise ResisError("Choose a course-only RESIS JSON snapshot under 16 MB.")
                snapshot = receive(term, json.loads(uploaded.read()))
                messages.success(request, snapshot.note)
                return redirect("workflow:resis", pk=pk)
            except (ResisError, ValueError, UnicodeError) as exc:
                messages.error(request, str(exc))
    return render(
        request,
        "workflow/resis.html",
        {
            "term": term,
            "connection": connection,
            "pairing": pairing,
            "snapshot": term.resis_snapshots.first(),
            "active_page": "settings",
            "onboarding": bool(
                getattr(term, "setup", None) and not term.setup.onboarding_complete
            ),
        },
    )


def cors(request, response):
    origin = request.headers.get("Origin", "")
    if re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
        response["Access-Control-Allow-Origin"] = origin
        response["Vary"] = "Origin"
        response["Access-Control-Allow-Methods"] = "POST, OPTIONS"
        response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        response["Access-Control-Allow-Private-Network"] = "true"
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def bridge(request, action):
    if action not in ("pair", "snapshot"):
        return HttpResponse(status=404)
    if request.method == "OPTIONS":
        return cors(request, HttpResponse(status=204))
    try:
        if len(request.body) > MAX_SNAPSHOT_BYTES:
            raise ResisError("Snapshot is too large.")
        payload = json.loads(request.body)
        if not isinstance(payload, dict):
            raise ResisError("Invalid request.")
        with transaction.atomic():
            if action == "pair":
                code = payload.get("code", "")
                if not isinstance(code, str) or not 40 <= len(code) <= 80:
                    raise ResisError("Pairing code is invalid or expired.")
                connection = (
                    ResisConnection.objects.select_for_update()
                    .filter(pairing_hash=digest(code), pairing_expires__gt=timezone.now())
                    .select_related("owner", "term")
                    .first()
                )
            else:
                header = request.headers.get("Authorization", "")
                token = header.removeprefix("Bearer ")
                connection = (
                    ResisConnection.objects.select_for_update()
                    .filter(token_hash=digest(token), enabled=True)
                    .select_related("owner", "term")
                    .first()
                    if 40 <= len(token) <= 80
                    else None
                )
            if (
                not connection
                or not connection.owner.is_active
                or not connection.owner.has_perm("core.upload_data")
            ):
                return cors(
                    request,
                    JsonResponse(
                        {"error": "Connection is invalid, revoked or expired."}, status=403
                    ),
                )
            if action == "pair":
                token = secrets.token_urlsafe(32)
                connection.token_hash = digest(token)
                connection.pairing_hash = ""
                connection.pairing_expires = None
                connection.enabled = True
                connection.save()
                result = {
                    "token": token,
                    "term": connection.term.code,
                    "name": connection.term.name,
                }
            else:
                snapshot = receive(connection.term, payload)
                connection.last_received = timezone.now()
                connection.save(update_fields=["last_received"])
                result = {
                    "sections": len(snapshot.courses),
                    "applied": snapshot.applied,
                    "message": snapshot.note,
                    "updated": snapshot.source_updated_at.isoformat(),
                }
        if action == "snapshot" and snapshot.applied:
            from .google_client import GoogleError
            from .google_forms import refresh_course_choices

            try:
                custom = getattr(connection.term, "google_intake", None)
                if (
                    getattr(getattr(connection.term, "setup", None), "intake_provider", "")
                    == "google_app"
                    and custom
                    and custom.deployment_url
                ):
                    from .google_intake import configure

                    configure(custom)
                    result["message"] += " Student form courses and CRN matches updated on Google."
                else:
                    result["message"] += " " + refresh_course_choices(connection.term)
            except GoogleError:
                result["message"] += (
                    " Course choices updated in CAP-SIS. Retry the Google update "
                    "from student form controls."
                )
        return cors(request, JsonResponse(result))
    except (ResisError, ValueError, UnicodeError):
        return cors(
            request,
            JsonResponse(
                {
                    "error": (
                        "Invalid RESIS data, wrong semester, or stale source. "
                        "Check the connector and retry."
                    )
                },
                status=400,
            ),
        )

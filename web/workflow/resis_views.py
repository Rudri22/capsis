import hashlib
import json
import re
import secrets
from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from accounts.decorators import permission_needed
from core.models import Term

from . import services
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
    if request.method == "GET" and request.GET.get("status") == "1":
        paired = bool(
            connection
            and connection.enabled
            and connection.owner.is_active
            and connection.owner.has_perm("core.upload_data")
        )
        return JsonResponse(
            {
                "paired": paired,
                "online": bool(
                    paired
                    and connection.last_seen
                    and connection.last_seen > timezone.now() - timedelta(seconds=90)
                ),
                "resis_open": bool(paired and connection.resis_open),
                "received": connection.last_received.isoformat()
                if paired and connection.last_received
                else "",
                "error": connection.last_error if paired else "",
            }
        )
    if services.setup_locked(term):
        if request.method == "POST":
            raise PermissionDenied("Semester setup is complete and locked.")
        return redirect("workflow:semester_settings_hub", pk=pk)
    pairing = ""
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "remote_sync":
            if (
                not connection
                or not connection.enabled
                or not connection.owner.is_active
                or not connection.owner.has_perm("core.upload_data")
            ):
                return JsonResponse({"error": "Connect the Chrome connector first."}, status=400)
            if (
                not connection.last_seen
                or connection.last_seen < timezone.now() - timedelta(seconds=90)
                or not connection.resis_open
            ):
                return JsonResponse(
                    {"error": "Open RESIS in Chrome with the connector enabled."}, status=400
                )
            connection.sync_requested = True
            connection.last_error = ""
            connection.save(update_fields=["sync_requested", "last_error"])
            return JsonResponse({"queued": True})
        elif action in ("pair", "auto_pair"):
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
            "onboarding": bool(getattr(term, "setup", None) and not term.setup.onboarding_complete),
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
    if action not in ("pair", "snapshot", "heartbeat"):
        return HttpResponse(status=404)
    if request.method == "OPTIONS":
        return cors(request, HttpResponse(status=204))
    authenticated_connection = None
    try:
        if len(request.body) > MAX_SNAPSHOT_BYTES:
            raise ResisError("Snapshot is too large.")
        try:
            payload = json.loads(request.body)
        except ValueError as exc:
            raise ResisError("The connector sent invalid JSON.") from exc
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
            elif action == "heartbeat":
                connection.last_seen = timezone.now()
                connection.resis_open = payload.get("resis_open") is True
                if "error" in payload:
                    connection.last_error = str(payload["error"])[:250]
                wanted = connection.sync_requested and connection.resis_open
                if wanted:
                    connection.sync_requested = False
                connection.save(
                    update_fields=["last_seen", "resis_open", "last_error", "sync_requested"]
                )
                result = {"sync_requested": wanted}
            else:
                authenticated_connection = connection
                snapshot = receive(connection.term, payload)
                connection.last_received = timezone.now()
                connection.last_seen = connection.last_received
                connection.resis_open = True
                connection.last_error = ""
                connection.sync_requested = False
                connection.save(
                    update_fields=[
                        "last_received",
                        "last_seen",
                        "resis_open",
                        "last_error",
                        "sync_requested",
                    ]
                )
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
    except ResisError as exc:
        error = str(exc)
        if authenticated_connection:
            ResisConnection.objects.filter(
                pk=authenticated_connection.pk,
                enabled=True,
                token_hash=authenticated_connection.token_hash,
            ).update(last_error=error[:250])
        return cors(request, JsonResponse({"error": error}, status=400))

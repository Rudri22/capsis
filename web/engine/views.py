import logging

from celery.result import AsyncResult
from django.conf import settings
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import ngettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from kombu.exceptions import KombuError
from redis.exceptions import RedisError

from accounts.decorators import permission_needed

from .forms import GenerateForm
from .tasks import generate_suggestions

logger = logging.getLogger(__name__)


def _report_success(request, result):
    count = result.get("generated", result.get("done", 0))
    messages.success(
        request,
        ngettext(
            "Suggestions generated for %(count)d request.",
            "Suggestions generated for %(count)d requests.",
            count,
        ) % {"count": count},
    )
    skipped = result.get("skipped", 0)
    if skipped:
        messages.warning(
            request,
            ngettext(
                "%(count)d request has no candidate sections.",
                "%(count)d requests have no candidate sections.",
                skipped,
            ) % {"count": skipped},
        )
    blocked = result.get("blocked", 0)
    if blocked:
        messages.warning(
            request,
            ngettext(
                "%(count)d request clashes with every section; review it manually.",
                "%(count)d requests clash with every section; review them manually.",
                blocked,
            ) % {"count": blocked},
        )


def _start_error(request, text):
    if request.headers.get("HX-Request") == "true":
        return render(request, "engine/progress.html", {"job_error": text})
    messages.error(request, text)
    return redirect("core:home")


@permission_needed("core.generate_suggestions")
@require_POST
def generate(request):
    form = GenerateForm(request.POST)
    if not form.is_valid():
        return _start_error(request, "Select an existing term before generating suggestions.")
    try:
        job = generate_suggestions.apply_async(args=[form.cleaned_data["term"].pk], retry=False)
    except (KombuError, RedisError, OSError):
        logger.exception("Could not queue suggestion generation")
        return _start_error(request, "The job service is unavailable. Please try again shortly.")
    # The documented SQLite/inline development mode has no Redis result backend.
    if settings.CELERY_TASK_ALWAYS_EAGER:
        if not job.successful():
            return _start_error(request, "Suggestion generation failed. Please try again.")
        _report_success(request, job.result)
        if request.headers.get("HX-Request") == "true":
            return HttpResponse(headers={"HX-Refresh": "true"})
        return redirect("core:home")
    jobs = request.session.get("suggestion_jobs", {})
    jobs[str(job.id)] = form.cleaned_data["term"].pk
    # Only expose jobs started in this admin's session, and bound session growth.
    request.session["suggestion_jobs"] = dict(list(jobs.items())[-10:])
    request.session["active_suggestion_job"] = str(job.id)
    if request.headers.get("HX-Request") == "true":
        return render(request, "engine/progress.html", {"job_id": str(job.id)}, status=202)
    return redirect("core:home")


@permission_needed("core.generate_suggestions")
@require_GET
@never_cache
def status(request, job_id):
    job_id = str(job_id)
    if job_id not in request.session.get("suggestion_jobs", {}):
        raise Http404
    try:
        job = AsyncResult(job_id)
        state = job.state
        progress = job.info if state == "PROGRESS" else {}
        result = job.result if state == "SUCCESS" else {}
    except (KombuError, RedisError, OSError):
        logger.exception("Could not read suggestion job status")
        return render(
            request,
            "engine/progress.html",
            {"job_id": job_id, "job_notice": "Reconnecting to the job service..."},
        )
    context = {"job_id": job_id, "done": 0, "total": 0, "percent": 0}
    if state == "PROGRESS":
        done, total = progress.get("done", 0), progress.get("total", 0)
        percent = min(100, int(100 * done / total)) if total else 0
        context.update(done=done, total=total, percent=percent)
    if state in {"FAILURE", "REVOKED"}:
        context["job_error"] = "Suggestion generation failed. Please try again or contact an admin."
    response = render(request, "engine/progress.html", context)
    if state in {"SUCCESS", "FAILURE", "REVOKED"}:
        if request.session.get("active_suggestion_job") == job_id:
            request.session.pop("active_suggestion_job")
            if state == "SUCCESS":
                _report_success(request, result)
        if state == "SUCCESS":
            response["HX-Refresh"] = "true"
    return response

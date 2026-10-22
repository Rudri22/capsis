from django.shortcuts import render

from accounts.decorators import permission_needed
from core.models import Request


@permission_needed("core.view_request")
def queue(request):
    """Review queue. Task F (Sprint 2) adds HTMX filters (course, status, error type) and search."""
    requests = Request.objects.select_related("student", "course").order_by("submitted_at")[:200]
    return render(request, "review/queue.html", {"requests": requests})

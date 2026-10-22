from django.db.models import Prefetch
from django.shortcuts import render

from accounts.decorators import permission_needed
from core.models import Request, Suggestion
from engine.scoring import get_scorer


@permission_needed("core.view_request")
def queue(request):
    """Review queue. Task F (Sprint 2) adds HTMX filters (course, status, error type) and search."""
    requests = (
        Request.objects.select_related("student", "course")
        .prefetch_related(
            Prefetch(
                "suggestions",
                queryset=Suggestion.objects.filter(model_version=get_scorer().version)
                .select_related("section")
                .order_by("rank"),
                to_attr="ranked_suggestions",
            )
        )
        .order_by("submitted_at")[:200]
    )
    return render(request, "review/queue.html", {"requests": requests})

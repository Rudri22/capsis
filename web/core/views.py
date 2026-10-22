from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import render

from .models import Request, Term


@login_required
def home(request):
    """Landing page after login. Task E (overview dashboard) replaces these cards with charts."""
    term = Term.objects.filter(is_active=True).first() or Term.objects.first()
    qs = Request.objects.filter(term=term) if term else Request.objects.none()
    by_status = dict(qs.values_list("status").annotate(n=Count("id")))
    context = {
        "term": term,
        "total": qs.count(),
        "pending": by_status.get(Request.Status.PENDING, 0)
        + by_status.get(Request.Status.SUGGESTED, 0),
        "approved": by_status.get(Request.Status.APPROVED, 0)
        + by_status.get(Request.Status.REVISED, 0),
        "rejected": by_status.get(Request.Status.REJECTED, 0),
        "job_id": request.session.get("active_suggestion_job"),
    }
    return render(request, "core/home.html", context)

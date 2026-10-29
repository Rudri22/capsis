from django.urls import reverse
from django.utils import timezone

from core.models import Term

from .models import Offer, Verification


def term_context(request):
    selected = request.session.get("selected_term")
    term = Term.objects.filter(pk=selected).first() if selected else None
    items = []
    if term and request.user.is_authenticated and request.user.has_perm("core.view_request"):
        failed = Offer.objects.filter(
            item__plan__term=term, item__plan__active=True, active=True, delivery="failed"
        ).count()
        expired = Offer.objects.filter(
            item__plan__term=term,
            item__plan__active=True,
            active=True,
            delivery="sent",
            item__outcome__in=["alternative", "conditional"],
            reply="waiting",
            expires_at__lte=timezone.now(),
        ).count()
        review = Verification.objects.filter(
            item__plan__term=term,
            item__plan__active=True,
            status__in=["needs_review", "conditions_not_met", "needs_attention"],
        ).count()
        for count, message, route in [
            (failed, "email deliveries need a retry", "emails"),
            (expired, "student response deadlines have expired", "tracking"),
            (review, "registration results need attention", "tracking"),
        ]:
            if count:
                items.append(
                    {
                        "text": f"{count} {message}",
                        "url": reverse("workflow:" + route) + f"?term={term.pk}",
                    }
                )
    return {"selected_term": term, "notification_items": items}

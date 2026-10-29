from celery import shared_task
from django.contrib.auth import get_user_model

from .communications import send_batch
from .models import Offer, Plan
from .services import WorkflowError


@shared_task
def deliver_offers(plan_id, actor_id, base, reminder=False):
    actor = get_user_model().objects.get(pk=actor_id)
    if not actor.is_active or not actor.has_perm("core.decide_request"):
        return {"sent": 0, "failed": 0, "error": "Coordinator access is no longer available."}
    plan = Plan.objects.get(pk=plan_id)
    try:
        sent, failed = send_batch(plan, actor, base, reminder)
    except WorkflowError:
        Offer.objects.filter(
            item__plan=plan, active=True, delivery__in=["pending", "failed"]
        ).update(
            delivery="failed",
            delivery_error="Review the plan, recipients and email setup before retrying.",
        )
        return {"sent": 0, "failed": 0, "error": "The outgoing batch requires review."}
    return {"sent": sent, "failed": failed}

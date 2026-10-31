from celery import shared_task
from django.contrib.auth import get_user_model
from django.utils import timezone

from .communications import send_batch
from .google_client import GoogleError
from .google_forms import set_accepting, sync
from .google_models import GoogleFormConnection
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


def copy_connected_forms(term_id=None):
    connections = (
        GoogleFormConnection.objects.filter(form_id__isnull=False, account__user__is_active=True)
        .exclude(form_id="")
        .select_related("term__workflow", "account__user")
    )
    if term_id is not None:
        connections = connections.filter(term_id=term_id)
    result = {"copied": 0, "loaded": 0, "failed": 0}
    for connection in connections:
        try:
            semester = connection.term.workflow
            if connection.accepting and semester.closes_at and semester.closes_at <= timezone.now():
                set_accepting(connection, False, connection.account.user)
            copied, loaded = sync(connection)
            result["copied"] += copied
            result["loaded"] += loaded
        except GoogleError as exc:
            connection.last_sync_error = str(exc)[:300]
            connection.save(update_fields=["last_sync_error"])
            result["failed"] += 1
    return result


@shared_task(name="workflow.tasks.sync_google_forms")
def sync_google_forms():
    return copy_connected_forms()

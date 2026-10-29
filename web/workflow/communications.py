"""Reviewed outbound offers and authenticated, revision-specific student consent."""

from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.models import Term

from .models import Item, Offer, StudentAccess
from .services import WorkflowError, record, revalidate, source_digest, verification_change


def offer_text(item, link):
    section = (
        f"{item.request.course.code}, section {item.section.number}"
        if item.section
        else item.request.course.code
    )
    condition = (
        f"\nCondition: drop {item.drop_section.course.code}, section "
        f"{item.drop_section.number}, only after agreeing to this offer."
        if item.drop_section
        else ""
    )
    return (
        f"CAP-SIS: {item.get_outcome_display()}\nSemester: {item.plan.term}\n"
        f"Request: {section}\n\n{item.reason}{condition}\n\n"
        f"Review this offer while signed in with your student account:\n{link}\n\n"
        "This is a recommendation, not a seat reservation or registration. "
        "Complete any agreed changes in the official university system."
    )


def token_for(offer):
    return signing.dumps(
        {"offer": str(offer.token), "revision": offer.revision}, salt="capsis-offer", compress=True
    )


def offer_url(offer, base):
    return base.rstrip("/") + reverse("workflow:offer", args=[token_for(offer)])


@transaction.atomic
def prepare(plan, actor):
    Term.objects.select_for_update().get(pk=plan.term_id)
    errors = revalidate(plan)
    approved = list(
        plan.items.filter(approval=Item.Approval.APPROVED).select_related(
            "request__student", "request__course", "section", "drop_section__course"
        )
    )
    if any(errors[item.pk] for item in approved):
        raise WorkflowError("The plan changed or has validation issues. Review before emailing.")
    if not approved:
        raise WorkflowError("Approve decisions before preparing emails.")
    identities = {
        a.student_id: a
        for a in StudentAccess.objects.filter(
            student_id__in=[i.request.student_id for i in approved]
        ).select_related("user")
    }
    missing = [
        i.request.student.pseudonym
        for i in approved
        if i.request.student_id not in identities
        or not identities[i.request.student_id].user.email
        or not identities[i.request.student_id].user.is_active
    ]
    if missing:
        raise WorkflowError(
            "Link active student accounts with verified email addresses first: "
            + ", ".join(missing[:5])
        )
    expires = timezone.now() + timedelta(days=7)
    if plan.term.workflow.registration_deadline:
        expires = min(expires, plan.term.workflow.registration_deadline)
    if expires <= timezone.now():
        raise WorkflowError("The offer deadline has passed.")
    for item in approved:
        access = identities[item.request.student_id]
        previous = Offer.objects.filter(item=item, revision=item.revision).first()
        if previous and previous.recipient != access.user.email:
            previous.active = False
            previous.save(update_fields=["active"])
            item.revision += 1
            item.save(update_fields=["revision"])
            record(actor, plan.term, "offer_recipient_changed", item, revision=item.revision)
        Offer.objects.get_or_create(
            item=item,
            revision=item.revision,
            defaults={"recipient": access.user.email, "expires_at": expires},
        )
    record(actor, plan.term, "prepare_emails", count=len(approved))
    return approved


@transaction.atomic
def send_batch(plan, actor, base, reminder=False):
    if not settings.WORKFLOW_EMAIL_ENABLED:
        raise WorkflowError("Email delivery is not configured. The reviewed drafts remain saved.")
    Term.objects.select_for_update().get(pk=plan.term_id)
    errors = revalidate(plan)
    offers = Offer.objects.select_for_update(of=("self",)).filter(item__plan=plan, active=True)
    if reminder:
        offers = (
            offers.filter(delivery="sent")
            .exclude(reply=Offer.Reply.DECLINED)
            .exclude(item__outcome=Item.Outcome.CANNOT)
            .exclude(item__verification__status="resolved")
        )
    else:
        offers = offers.filter(delivery__in=["pending", "failed"])
    sent, failed = 0, 0
    selected = list(
        offers.select_related(
            "item__request__course",
            "item__drop_section__course",
            "item__section",
            "item__plan__term",
        )
    )
    # Validate the entire reviewed batch before any external delivery is attempted.
    for offer in selected:
        item = offer.item
        if (
            item.approval != Item.Approval.APPROVED
            or errors[item.pk]
            or offer.revision != item.revision
            or offer.expires_at <= timezone.now()
        ):
            raise WorkflowError("An offer is expired, changed or no longer approved.")
        access = (
            StudentAccess.objects.select_related("user")
            .filter(student_id=item.request.student_id)
            .first()
        )
        if not access or not access.user.is_active or access.user.email != offer.recipient:
            raise WorkflowError("A student account/email changed. Re-prepare the offers.")
    for offer in selected:
        item = offer.item
        try:
            count = send_mail(
                ("Reminder: " if reminder else "") + f"CAP-SIS offer · {plan.term}",
                offer_text(item, offer_url(offer, base)),
                settings.DEFAULT_FROM_EMAIL,
                [offer.recipient],
                fail_silently=False,
            )
            if count != 1:
                raise RuntimeError("Delivery backend did not accept the message")
        except Exception:
            offer.delivery = "failed"
            offer.delivery_error = "Delivery failed. Check the email service before retrying."
            failed += 1
        else:
            offer.delivery, offer.sent_at, offer.delivery_error = "sent", timezone.now(), ""
            sent += 1
        offer.save(update_fields=["delivery", "sent_at", "delivery_error"])
        record(
            actor,
            plan.term,
            "reminder" if reminder else "send_email",
            item,
            delivery=offer.delivery,
            revision=offer.revision,
        )
    return sent, failed


def load_offer(token, user):
    try:
        payload = signing.loads(token, salt="capsis-offer", max_age=7 * 86400)
        offer = Offer.objects.select_related(
            "item__plan__term",
            "item__request__student",
            "item__request__course",
            "item__section",
            "item__drop_section__course",
        ).get(token=payload["offer"], revision=payload["revision"])
    except (signing.BadSignature, Offer.DoesNotExist, KeyError, ValueError) as exc:
        raise WorkflowError("This offer link is invalid or expired.") from exc
    if not StudentAccess.objects.filter(user=user, student=offer.item.request.student).exists():
        raise WorkflowError("Sign in with the student account this offer belongs to.")
    if user.email != offer.recipient:
        raise WorkflowError("The account email changed. Contact the coordinator for a new offer.")
    if (
        not offer.active
        or not offer.item.plan.active
        or offer.revision != offer.item.revision
        or offer.expires_at <= timezone.now()
        or offer.item.approval != Item.Approval.APPROVED
    ):
        raise WorkflowError(
            "This offer was changed, withdrawn or expired. Contact the coordinator."
        )
    if offer.item.plan.input_digest != source_digest(offer.item.plan.term):
        raise WorkflowError("The underlying data changed. Contact the coordinator for a new offer.")
    setup = offer.item.plan.term.workflow
    if setup.forms_open or not setup.enrollment_complete or not setup.resource_reviewed:
        raise WorkflowError("This plan requires coordinator revalidation.")
    if offer.delivery != "sent":
        raise WorkflowError("This offer has not been issued yet. Contact the coordinator.")
    return offer


@transaction.atomic
def respond(token, user, response):
    offer = load_offer(token, user)
    Term.objects.select_for_update().get(pk=offer.item.plan.term_id)
    offer = load_offer(token, user)  # serialize against revisions and withdrawal
    if offer.item.outcome == Item.Outcome.CANNOT:
        raise WorkflowError("No response is required for this notice.")
    if response not in (Offer.Reply.ACCEPTED, Offer.Reply.DECLINED):
        raise WorkflowError("Choose Accept or Decline.")
    if offer.reply != Offer.Reply.WAITING:
        raise WorkflowError("A response has already been recorded for this offer.")
    offer.reply, offer.replied_at = response, timezone.now()
    offer.save(update_fields=["reply", "replied_at"])
    record(
        user,
        offer.item.plan.term,
        "student_response",
        offer.item,
        reply=response,
        revision=offer.revision,
    )
    if response == Offer.Reply.DECLINED:
        verification_change(offer.item, "declined", {"offer": offer.pk})
    return offer

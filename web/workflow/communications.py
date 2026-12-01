"""Reviewed outbound offers and authenticated, revision-specific student consent."""

from datetime import timedelta
from urllib.parse import quote, urlencode

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.models import Term

from .google_intake_models import GoogleIntakeResponse
from .google_models import GoogleFormResponse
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


def request_recipient(row):
    """Only use contact records already linked to this student or request."""
    access = (
        StudentAccess.objects.filter(student_id=row.student_id, user__is_active=True)
        .select_related("user")
        .first()
    )
    addresses = [access.user.email] if access else []
    for model in (GoogleFormResponse, GoogleIntakeResponse):
        addresses.extend(
            model.objects.filter(
                request=row,
                connection__term_id=row.term_id,
                email_verified=True,
                state=GoogleFormResponse.State.IMPORTED,
            )
            .values_list("respondent_email", flat=True)
            .distinct()
        )
    valid = {}
    for email in addresses:
        email = email.strip()
        if any(char.isspace() or char in ",;" for char in email):
            continue
        try:
            validate_email(email)
        except ValidationError:
            continue
        valid.setdefault(email.casefold(), email)
    if len(valid) != 1:
        return "", ""
    email = next(iter(valid.values()))
    name = (
        access.user.get_short_name()
        if access and access.user.email.casefold() == email.casefold()
        else ""
    )
    return email, " ".join(name.split())


def review_email_draft(row, item, demo_run=None):
    from . import demo_tree
    from .services import replay_review_available

    term = row.term
    run = demo_run if demo_run is not None else demo_tree.saved_run(term)
    choice = run.get("recommendations", {}).get(str(row.pk))
    records = demo_tree.review_records(term) if choice else {}
    record = records.get(row.pk, {})
    section_id = record.get("section_id")
    return request_email_draft(
        row,
        item,
        walkthrough=replay_review_available(term),
        review=record.get("agreed"),
        demo_section=term.sections.filter(pk=section_id).first() if section_id else None,
        choice=choice,
        demo_drop=record.get("drop"),
    )


def request_email_draft(
    row, item, *, walkthrough=False, review=None, choice=None, demo_section=None, demo_drop=None
):
    course = row.course.code
    semester = row.term.name
    section = None
    if item and item.approval == Item.Approval.REJECTED:
        accepted = False
    elif item and item.approval == Item.Approval.APPROVED and not item.validation_errors:
        if item.outcome == Item.Outcome.CANNOT:
            accepted = False
        elif item.section_id:
            accepted, section = True, item.section
        else:
            return None
    elif walkthrough and review is not None:
        accepted = review
        if accepted:
            section = demo_section
            if section is None and choice == "requested section":
                section = row.requested_section
    else:
        return None

    email, name = ("", "") if walkthrough else request_recipient(row)
    outcome = "Accepted" if accepted else "Rejected"
    subject = f"{course} request {outcome.lower()} · {semester}"
    if not accepted:
        message = "We are unable to offer you a seat for this request."
    elif not section:
        message = "The department will confirm your assigned section and CRN separately."
    else:
        if (item and item.outcome == Item.Outcome.ALTERNATIVE) or (
            row.requested_section_id and section.pk != row.requested_section_id
        ):
            message = f"We can offer you a seat in section {section.number}, CRN {section.crn}."
        else:
            message = f"Approved section: {section.number}, CRN {section.crn}."
        if item and item.drop_section_id:
            drop = item.drop_section
            condition = f"{drop.course.code}, section {drop.number}"
        elif not item and walkthrough and demo_drop:
            condition = (
                f'{demo_drop["course"]}, section {demo_drop["section"]}, CRN {demo_drop["crn"]}'
            )
        else:
            condition = ""
        if condition:
            message += f"\nThis change is conditional on dropping {condition}."

    if accepted:
        requested = (
            f"Requested CRN: {row.requested_section.crn}"
            if row.requested_section_id
            else "Requested CRN: No specific CRN on file"
        )
        message = f"{requested}\n{message}"

    greeting_name = name or "[ Student's name ]"
    message_text = (
        f"Dear {greeting_name},\n\n"
        f"Your request for {course} in {semester} has been {outcome.lower()}.\n\n"
        f"{message}"
    )
    note = (
        "Beyond the above suggestions, the ECE department will not consider "
        "any requests for changes in your schedule!"
        if accepted
        else ""
    )
    phone = "+961 1 35 00 00 – Ex: 3520"
    body = (
        f"{message_text}\n\n"
        + (f"Note: {note}\n\n" if note else "")
        + (
            f"Regards,\n\nDepartment of Electrical and Computer Engineering\n"
            f"American University of Beirut\nT {phone}\n"
            "www.aub.edu.lb/ece"
        )
    )
    query = urlencode({"subject": subject}, quote_via=quote)
    return {
        "subject": subject,
        "outcome": outcome,
        "body": body,
        "message": message_text,
        "note": note,
        "phone": phone,
        "recipient": email,
        "outlook_url": f"https://outlook.office.com/mail/deeplink/compose?{query}",
        "walkthrough": walkthrough,
    }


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
    if setup.forms_open:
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

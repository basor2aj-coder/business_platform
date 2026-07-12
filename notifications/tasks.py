from __future__ import annotations

import logging

from django.conf import settings

from customers.models import Customer

from .models import NotificationLog

logger = logging.getLogger(__name__)

OPT_OUT_KEYWORDS = {"stop", "stopall", "unsubscribe", "cancel", "end", "quit"}
OPT_OUT_CONFIRMATION = (
    "You've been unsubscribed and won't receive further texts from us. "
    "Contact us directly if you need anything."
)


def is_opt_out_keyword(body: str) -> bool:
    return body.strip().lower() in OPT_OUT_KEYWORDS


def _dispatch_sms(to_number: str, body: str) -> None:
    if settings.NOTIFICATIONS_DRY_RUN or not settings.TWILIO_ACCOUNT_SID:
        logger.info("NOTIFICATIONS_DRY_RUN: would send SMS to %s: %s", to_number, body)
        return

    from twilio.rest import Client

    client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    client.messages.create(to=to_number, from_=settings.TWILIO_FROM_NUMBER, body=body)


def _dispatch_email(to_address: str, subject: str, body: str) -> None:
    if settings.NOTIFICATIONS_DRY_RUN:
        logger.info("NOTIFICATIONS_DRY_RUN: would email %s (%s): %s", to_address, subject, body)
        return

    import boto3

    ses = boto3.client("ses", region_name=settings.AWS_REGION)
    ses.send_email(
        Source=settings.DEFAULT_FROM_EMAIL,
        Destination={"ToAddresses": [to_address]},
        Message={"Subject": {"Data": subject}, "Body": {"Text": {"Data": body}}},
    )


def send_sms(customer: Customer, body: str) -> NotificationLog | None:
    """Send an SMS to ``customer`` if (and only if) they've opted in.

    This is the single enforcement point for SMS opt-in across the app —
    every code path that sends a text (AI booking assistant, follow-ups,
    manual staff sends) goes through this function rather than calling
    Twilio directly, so opt-out is never something a caller can forget.
    """

    if not customer.sms_opt_in or not customer.phone_number:
        return None

    _dispatch_sms(customer.phone_number, body)
    return NotificationLog.objects.create(
        business=customer.business,
        customer=customer,
        kind=NotificationLog.Kind.SMS,
        body=body,
    )


def send_email(customer: Customer, subject: str, body: str) -> NotificationLog | None:
    if not customer.email:
        return None

    _dispatch_email(customer.email, subject, body)
    return NotificationLog.objects.create(
        business=customer.business,
        customer=customer,
        kind=NotificationLog.Kind.EMAIL,
        subject=subject,
        body=body,
    )


def send_opt_out_confirmation(customer: Customer) -> NotificationLog | None:
    """Send the compliance-required confirmation after a STOP keyword.

    Bypasses the ``sms_opt_in`` gate in ``send_sms`` on purpose: the customer
    has just opted out, so ``send_sms`` would (correctly) refuse to send, but
    a one-time opt-out confirmation is itself required, not optional.
    """

    if not customer.phone_number:
        return None

    _dispatch_sms(customer.phone_number, OPT_OUT_CONFIRMATION)
    return NotificationLog.objects.create(
        business=customer.business,
        customer=customer,
        kind=NotificationLog.Kind.SMS,
        body=OPT_OUT_CONFIRMATION,
    )


def process_inbound_sms(business, from_number: str, body: str) -> Customer | None:
    """Handle an inbound SMS, including STOP-keyword opt-out.

    Intended to be called from the Twilio webhook view with the business
    resolved from the receiving Twilio number
    (``accounts.Business.twilio_phone_number``).
    """

    customer = Customer.all_objects.filter(business=business, phone_number=from_number).first()
    if customer is not None and is_opt_out_keyword(body):
        customer.opt_out_of_sms()
    return customer

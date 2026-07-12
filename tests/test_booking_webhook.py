from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.urls import reverse

from ai_assistant.models import Conversation
from core.context import tenant_context
from customers.models import Customer
from notifications.models import NotificationLog
from scheduling.models import Job

from .factories import BusinessFactory, CustomerFactory, JobFactory, UserFactory

WEBHOOK_URL = "/webhooks/twilio/sms/"


def _ai_response(text=None, stop_reason="end_turn", tool_calls=None):
    content = []
    for call in tool_calls or []:
        content.append(SimpleNamespace(type="tool_use", id=call["id"], name=call["name"], input=call["input"]))
    if text is not None:
        content.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(
        content=content,
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=100, output_tokens=20),
    )


@pytest.mark.django_db
def test_inbound_sms_from_unrecognized_number_is_ignored(client):
    response = client.post(WEBHOOK_URL, {"To": "+15550000000", "From": "+15551112222", "Body": "hi"})

    assert response.status_code == 200
    assert Customer.all_objects.count() == 0


@pytest.mark.django_db
def test_inbound_stop_keyword_opts_out_and_sends_confirmation_without_calling_ai(client):
    business = BusinessFactory(twilio_phone_number="+15559998888")
    customer = CustomerFactory(business=business, phone_number="+15551112222", sms_opt_in=True)

    with patch("ai_assistant.services.booking_assistant.create_message") as mock_create:
        response = client.post(
            WEBHOOK_URL, {"To": "+15559998888", "From": "+15551112222", "Body": "STOP"}
        )

    assert response.status_code == 200
    mock_create.assert_not_called()

    customer.refresh_from_db()
    assert customer.sms_opt_in is False
    assert customer.sms_opt_out_at is not None

    with tenant_context(business):
        assert Conversation.objects.count() == 0
        confirmation = NotificationLog.objects.get(customer=customer)
        assert "unsubscribed" in confirmation.body.lower()


@pytest.mark.django_db
def test_inbound_sms_creates_customer_and_books_tentative_hold(client):
    business = BusinessFactory(twilio_phone_number="+15559998888")

    tool_response = _ai_response(
        stop_reason="tool_use",
        tool_calls=[
            {
                "id": "toolu_1",
                "name": "create_appointment_hold",
                "input": {
                    "service_type": "AC tune-up",
                    "start": "2026-07-15T15:00:00Z",
                    "end": "2026-07-15T16:00:00Z",
                },
            }
        ],
    )
    final_response = _ai_response(text="Great, I've held Wednesday 10am for you — a team member will confirm shortly.")

    with patch(
        "ai_assistant.services.booking_assistant.create_message",
        side_effect=[tool_response, final_response],
    ) as mock_create:
        response = client.post(
            WEBHOOK_URL,
            {"To": "+15559998888", "From": "+15551112222", "Body": "Can I get an AC tune-up this week?"},
        )

    assert response.status_code == 200
    assert mock_create.call_count == 2

    with tenant_context(business):
        customer = Customer.objects.get(phone_number="+15551112222")
        assert customer.sms_opt_in is True

        conversation = Conversation.objects.get(customer=customer)
        assert conversation.channel == Conversation.Channel.SMS
        assert conversation.messages.count() == 2  # customer text + assistant reply

        job = Job.objects.get(customer=customer)
        assert job.status == Job.Status.REQUESTED
        assert job.ai_suggested_slot is True
        assert job.service_type == "AC tune-up"

        reply_log = NotificationLog.objects.get(customer=customer)
        assert "held" in reply_log.body.lower()


@pytest.mark.django_db
def test_inbound_sms_reuses_open_conversation_for_same_customer(client):
    business = BusinessFactory(twilio_phone_number="+15559998888")
    customer = CustomerFactory(business=business, phone_number="+15551112222", sms_opt_in=True)
    with tenant_context(business):
        existing = Conversation.objects.create(
            business=business, customer=customer, channel=Conversation.Channel.SMS
        )

    with patch(
        "ai_assistant.services.booking_assistant.create_message",
        return_value=_ai_response(text="Sure thing!"),
    ):
        client.post(WEBHOOK_URL, {"To": "+15559998888", "From": "+15551112222", "Body": "hello again"})

    with tenant_context(business):
        assert Conversation.objects.count() == 1
        assert Conversation.objects.get().pk == existing.pk


@pytest.mark.django_db
def test_ai_failure_escalates_conversation_and_sends_fallback_reply(client):
    business = BusinessFactory(twilio_phone_number="+15559998888")

    with patch(
        "ai_assistant.services.booking_assistant.create_message",
        side_effect=RuntimeError("Anthropic API unavailable"),
    ):
        response = client.post(
            WEBHOOK_URL,
            {"To": "+15559998888", "From": "+15551112222", "Body": "Can I book a repair?"},
        )

    assert response.status_code == 200

    with tenant_context(business):
        customer = Customer.objects.get(phone_number="+15551112222")
        conversation = Conversation.objects.get(customer=customer)
        assert conversation.status == Conversation.Status.ESCALATED

        fallback_log = NotificationLog.objects.get(customer=customer)
        assert "trouble" in fallback_log.body.lower()


@pytest.mark.django_db
def test_job_confirm_view_moves_requested_job_to_scheduled(client):
    business = BusinessFactory()
    staff = UserFactory(business=business)
    staff.set_password("testpass123")
    staff.save()
    job = JobFactory(customer__business=business, business=business, status=Job.Status.REQUESTED)

    client.force_login(staff)
    response = client.post(reverse("scheduling:job-confirm", args=[job.pk]))

    assert response.status_code == 302
    with tenant_context(business):
        job.refresh_from_db()
        assert job.status == Job.Status.SCHEDULED


@pytest.mark.django_db
def test_job_confirm_view_is_tenant_isolated(client):
    business_a = BusinessFactory()
    business_b = BusinessFactory()
    staff_a = UserFactory(business=business_a)
    staff_a.set_password("testpass123")
    staff_a.save()
    job_b = JobFactory(customer__business=business_b, business=business_b, status=Job.Status.REQUESTED)

    client.force_login(staff_a)
    response = client.post(reverse("scheduling:job-confirm", args=[job_b.pk]))

    assert response.status_code == 404
    with tenant_context(business_b):
        job_b.refresh_from_db()
        assert job_b.status == Job.Status.REQUESTED

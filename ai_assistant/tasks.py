from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from core.context import tenant_context
from scheduling.models import Job

from .models import Conversation
from .services import admin_assistant, booking_assistant, followups, scheduling_optimizer

logger = logging.getLogger(__name__)

AI_UNAVAILABLE_REPLY = (
    "Sorry, we're having trouble right now — a team member will follow up with you shortly."
)


@shared_task
def task_suggest_slots(job_id: int) -> list[dict]:
    job = Job.all_objects.select_related("business").get(pk=job_id)
    with tenant_context(job.business):
        return scheduling_optimizer.suggest_slots(job)


@shared_task
def task_handle_customer_message(conversation_id: int, message_text: str) -> int | None:
    conversation = Conversation.all_objects.select_related("business", "customer").get(
        pk=conversation_id
    )
    with tenant_context(conversation.business):
        try:
            message = booking_assistant.handle_customer_message(conversation, message_text)
            reply_text = message.content
            message_id = message.id
        except Exception:
            # The Claude API call is the one external dependency in this whole
            # request path with no application-level guardrail otherwise — if
            # it's down or misconfigured, the customer must still hear back
            # and a human must still find out (see DEVELOPER_GUIDE.md §9).
            logger.exception(
                "AI booking assistant failed for conversation %s; escalating to staff",
                conversation_id,
            )
            conversation.status = Conversation.Status.ESCALATED
            conversation.save(update_fields=["status"])
            reply_text = AI_UNAVAILABLE_REPLY
            message_id = None

        if conversation.channel == Conversation.Channel.SMS and conversation.customer is not None:
            from notifications.tasks import send_sms

            send_sms(conversation.customer, reply_text)
        return message_id


@shared_task
def task_draft_quote(job_id: int, notes: str) -> int:
    job = Job.all_objects.select_related("business", "customer").get(pk=job_id)
    with tenant_context(job.business):
        quote = admin_assistant.draft_quote(job, notes)
        return quote.id


@shared_task
def task_send_followups() -> int:
    """Celery Beat periodic task: send a review-request for recently completed jobs."""

    cutoff = timezone.now() - timedelta(hours=2)
    completed_jobs = Job.all_objects.filter(
        status=Job.Status.COMPLETED,
        completed_at__gte=cutoff,
    ).select_related("business", "customer")

    sent = 0
    for job in completed_jobs:
        with tenant_context(job.business):
            followups.send_review_request(job)
            sent += 1
    return sent

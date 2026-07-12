from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from core.context import tenant_context
from scheduling.models import Job

from .models import Conversation
from .services import admin_assistant, booking_assistant, followups, scheduling_optimizer


@shared_task
def task_suggest_slots(job_id: int) -> list[dict]:
    job = Job.all_objects.select_related("business").get(pk=job_id)
    with tenant_context(job.business):
        return scheduling_optimizer.suggest_slots(job)


@shared_task
def task_handle_customer_message(conversation_id: int, message_text: str) -> int:
    conversation = Conversation.all_objects.select_related("business").get(pk=conversation_id)
    with tenant_context(conversation.business):
        message = booking_assistant.handle_customer_message(conversation, message_text)
        return message.id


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

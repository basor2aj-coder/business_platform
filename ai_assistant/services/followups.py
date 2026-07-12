from __future__ import annotations

from django.conf import settings

from notifications.tasks import send_sms
from scheduling.models import Job

from ..client import get_client

SYSTEM_PROMPT = (
    "You write short, warm review-request texts for a small home-service "
    "business, sent to a customer after a completed job. Keep it under 300 "
    "characters, mention the service type by name, and include a clear ask "
    "for a review. No emoji, no hard sell."
)


def draft_review_request(job: Job) -> str:
    client = get_client()
    response = client.messages.create(
        model=settings.AI_ASSISTANT_MODEL,
        max_tokens=300,
        system=SYSTEM_PROMPT,
        thinking={"type": "adaptive"},
        output_config={"effort": "low"},
        messages=[
            {
                "role": "user",
                "content": (
                    f"Business: {job.business.name}\n"
                    f"Service: {job.service_type}\n"
                    f"Customer first name: {job.customer.first_name}"
                ),
            }
        ],
    )
    text_block = next(block for block in response.content if block.type == "text")
    return text_block.text


def send_review_request(job: Job) -> None:
    """Draft and send a review-request text for a completed job.

    ``notifications.tasks.send_sms`` is the single enforcement point for
    opt-in/opt-out — this function does not duplicate that check.
    """

    message = draft_review_request(job)
    send_sms(job.customer, message)

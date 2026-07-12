from __future__ import annotations

import json

from anthropic.types import MessageParam
from anthropic.types.json_output_format_param import JSONOutputFormatParam
from django.conf import settings

from billing.models import Quote, QuoteLineItem
from scheduling.models import Job

from ..client import get_client

LINE_ITEMS_FORMAT: JSONOutputFormatParam = {
    "type": "json_schema",
    "schema": {
        "type": "object",
        "properties": {
            "line_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "quantity": {"type": "number"},
                        "unit_price": {"type": "number"},
                    },
                    "required": ["description", "quantity", "unit_price"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["line_items"],
        "additionalProperties": False,
    },
}

SYSTEM_PROMPT = (
    "You draft line-item quotes for a small home-service business from a "
    "technician's short notes and the business's service catalog. Be "
    "conservative: only include items clearly implied by the notes. This is "
    "always a draft — a staff member reviews and edits pricing before it ever "
    "reaches a customer."
)


def draft_quote(job: Job, notes: str) -> Quote:
    """Create a DRAFT, AI-generated Quote from technician notes.

    Requires tenant context to already be set. The quote is never sent —
    ``Quote.mark_sent`` refuses to send an AI-generated quote that hasn't
    been reviewed (see billing.models.Quote and docs/DEVELOPER_GUIDE.md §5).
    """

    client = get_client()
    prompt = (
        f"Service type: {job.service_type}\n"
        f"Service catalog: {json.dumps(job.business.service_catalog)}\n"
        f"Technician notes: {notes}"
    )
    messages: list[MessageParam] = [{"role": "user", "content": prompt}]
    response = client.messages.create(
        model=settings.AI_ASSISTANT_MODEL,
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        thinking={"type": "adaptive"},
        output_config={"effort": "high", "format": LINE_ITEMS_FORMAT},
        messages=messages,
    )
    text_block = next(block for block in response.content if block.type == "text")
    data = json.loads(text_block.text)

    quote = Quote.objects.create(
        business=job.business,
        customer=job.customer,
        job=job,
        status=Quote.Status.DRAFT,
        ai_generated=True,
    )
    QuoteLineItem.objects.bulk_create(
        QuoteLineItem(
            quote=quote,
            description=item["description"],
            quantity=item["quantity"],
            unit_price=item["unit_price"],
        )
        for item in data["line_items"]
    )
    return quote

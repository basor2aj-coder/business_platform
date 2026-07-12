from __future__ import annotations

from typing import Any, cast

from anthropic.types import MessageParam, ToolParam, ToolResultBlockParam
from django.utils.dateparse import parse_datetime

from scheduling.models import Job

from ..client import create_message
from ..models import Conversation, Message

CHECK_AVAILABILITY_TOOL: ToolParam = {
    "name": "check_availability",
    "description": "Look up general appointment availability for a service type in the next two weeks.",
    "input_schema": {
        "type": "object",
        "properties": {"service_type": {"type": "string"}},
        "required": ["service_type"],
    },
}

CREATE_HOLD_TOOL: ToolParam = {
    "name": "create_appointment_hold",
    "description": (
        "Place a tentative hold on a time slot for the customer. This does NOT "
        "confirm the appointment — a staff member still reviews and confirms it "
        "before the customer is told it's final."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "service_type": {"type": "string"},
            "start": {"type": "string", "description": "ISO 8601 datetime"},
            "end": {"type": "string", "description": "ISO 8601 datetime"},
        },
        "required": ["service_type", "start", "end"],
    },
}

ESCALATE_TOOL: ToolParam = {
    "name": "escalate_to_human",
    "description": (
        "Hand this conversation off to a staff member. Use this for anything "
        "outside routine booking — custom pricing, complaints, or anything "
        "you're not confident about."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"reason": {"type": "string"}},
        "required": ["reason"],
    },
}

TOOLS: list[ToolParam] = [CHECK_AVAILABILITY_TOOL, CREATE_HOLD_TOOL, ESCALATE_TOOL]

SYSTEM_PROMPT = (
    "You are the booking assistant for a small home-service business, texting "
    "or chatting directly with a customer. Be brief and friendly. You can check "
    "general availability and place a tentative hold on a time slot, but you "
    "can never confirm a final price or a final booking yourself — a staff "
    "member always confirms holds before they're final. If the customer asks "
    "for anything you're not confident about, escalate to a human rather than "
    "guessing."
)

MAX_TOOL_ROUNDS = 4


def _execute_tool(conversation: Conversation, name: str, tool_input: dict[str, Any]) -> str:
    if name == "check_availability":
        open_jobs = Job.objects.filter(status=Job.Status.SCHEDULED).count()
        return (
            f"{open_jobs} jobs are already booked in the next two weeks. Offer "
            "the customer a couple of general windows (e.g. 'Tuesday or "
            "Wednesday morning') rather than an exact slot — exact times get "
            "confirmed once a hold is placed."
        )
    if name == "create_appointment_hold":
        if conversation.customer is None:
            return "No customer is linked to this conversation yet — escalate to a human."
        Job.objects.create(
            business=conversation.business,
            customer=conversation.customer,
            service_type=tool_input["service_type"],
            status=Job.Status.REQUESTED,
            scheduled_start=parse_datetime(tool_input["start"]),
            scheduled_end=parse_datetime(tool_input["end"]),
            ai_suggested_slot=True,
            notes="Tentative hold created by the AI booking assistant; needs staff confirmation.",
        )
        return "Hold created. A staff member will confirm it shortly."
    if name == "escalate_to_human":
        conversation.status = Conversation.Status.ESCALATED
        conversation.save(update_fields=["status"])
        return "Escalated to a staff member."
    raise ValueError(f"Unknown tool: {name}")


def handle_customer_message(conversation: Conversation, customer_text: str) -> Message:
    """Process one inbound customer message and return the assistant's reply.

    Requires tenant context to already be set. Runs a bounded tool-use loop
    (see docs/ARCHITECTURE.md §6) — every action that touches the schedule or
    hands off to staff goes through an explicit tool, never inferred from
    free text.
    """

    Message.objects.create(
        conversation=conversation, sender=Message.Sender.CUSTOMER, content=customer_text
    )

    history: list[MessageParam] = [
        {
            "role": "user" if m.sender == Message.Sender.CUSTOMER else "assistant",
            "content": m.content,
        }
        for m in conversation.messages.order_by("created_at")
    ]

    # Echo response.content back verbatim (not hand-rebuilt) on each round —
    # required to preserve thinking-block signatures when thinking and tool
    # use are interleaved in the same turn.
    response = None
    for _ in range(MAX_TOOL_ROUNDS):
        response = create_message(system=SYSTEM_PROMPT, messages=history, tools=TOOLS)
        history.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            break

        tool_results: list[ToolResultBlockParam] = [
            {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": _execute_tool(conversation, block.name, cast(dict[str, Any], block.input)),
            }
            for block in response.content
            if block.type == "tool_use"
        ]
        history.append({"role": "user", "content": tool_results})

    final_text = "".join(
        block.text for block in (response.content if response is not None else []) if block.type == "text"
    )
    if not final_text.strip():
        # Ran out of tool-use rounds without producing a reply — never leave
        # the customer with silence; hand off instead.
        conversation.status = Conversation.Status.ESCALATED
        conversation.save(update_fields=["status"])
        final_text = "Let me get a team member to help with this — they'll follow up shortly."
    usage = response.usage if response is not None else None
    return Message.objects.create(
        conversation=conversation,
        sender=Message.Sender.ASSISTANT,
        content=final_text,
        input_tokens=usage.input_tokens if usage else None,
        output_tokens=usage.output_tokens if usage else None,
    )

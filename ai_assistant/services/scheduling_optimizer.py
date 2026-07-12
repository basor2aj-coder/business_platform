from __future__ import annotations

import json
from typing import Any, cast

from anthropic.types import MessageParam, ToolParam

from accounts.models import User
from scheduling.models import Job

from ..client import create_message

PROPOSE_SLOTS_TOOL: ToolParam = {
    "name": "propose_slots",
    "description": "Propose candidate appointment slots for a job.",
    "input_schema": {
        "type": "object",
        "properties": {
            "slots": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "technician_id": {"type": "integer"},
                        "start": {"type": "string", "description": "ISO 8601 datetime"},
                        "end": {"type": "string", "description": "ISO 8601 datetime"},
                        "rationale": {"type": "string"},
                    },
                    "required": ["technician_id", "start", "end", "rationale"],
                },
            }
        },
        "required": ["slots"],
    },
}

SYSTEM_PROMPT = (
    "You help a small home-service business schedule appointments efficiently. "
    "Given a new job and the team's current schedule, propose 2-4 candidate time "
    "slots that minimize technician drive time and fit within business hours. "
    "You are proposing options for a human dispatcher to choose from — you are "
    "not booking anything."
)


def suggest_slots(job: Job) -> list[dict[str, Any]]:
    """Return AI-proposed candidate slots for ``job``.

    Requires tenant context to already be set (see
    ``core.context.tenant_context``) — callers are Celery tasks or views that
    have resolved the current business. Does not create or modify any
    ``Job`` — a dispatcher picks a slot and books it explicitly.
    """

    business = job.business
    technicians = business.staff.filter(role=User.Role.TECHNICIAN)
    upcoming_jobs = (
        Job.objects.filter(status=Job.Status.SCHEDULED)
        .exclude(pk=job.pk)
        .select_related("assigned_to")
    )

    context = {
        "business_hours": business.business_hours,
        "job": {
            "service_type": job.service_type,
            "service_address": job.service_address,
            "notes": job.notes,
        },
        "technicians": [
            {"id": tech.id, "name": tech.get_full_name() or tech.username}
            for tech in technicians
        ],
        "existing_schedule": [
            {
                "technician_id": scheduled.assigned_to_id,
                "start": scheduled.scheduled_start.isoformat()
                if scheduled.scheduled_start
                else None,
                "end": scheduled.scheduled_end.isoformat() if scheduled.scheduled_end else None,
                "service_address": scheduled.service_address,
            }
            for scheduled in upcoming_jobs
        ],
    }

    messages: list[MessageParam] = [{"role": "user", "content": json.dumps(context)}]
    response = create_message(system=SYSTEM_PROMPT, messages=messages, tools=[PROPOSE_SLOTS_TOOL])

    for block in response.content:
        if block.type == "tool_use" and block.name == "propose_slots":
            return cast(dict[str, Any], block.input).get("slots", [])
    return []

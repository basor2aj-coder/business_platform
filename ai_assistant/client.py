from __future__ import annotations

from typing import Literal

import anthropic
from anthropic.types import MessageParam, ToolParam
from django.conf import settings

DEFAULT_MAX_TOKENS = 4096

Effort = Literal["low", "medium", "high", "xhigh", "max"]


def get_client() -> anthropic.Anthropic:
    """A fresh Anthropic client using the tenant-agnostic platform API key.

    All Claude API calls in the application go through this module — see
    docs/DEVELOPER_GUIDE.md §5 — so model choice, prompt versions, and safety
    rules stay in one place instead of scattered across apps.
    """

    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)


def create_message(
    *,
    system: str,
    messages: list[MessageParam],
    tools: list[ToolParam] | None = None,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    effort: Effort = "high",
) -> anthropic.types.Message:
    client = get_client()
    return client.messages.create(
        model=settings.AI_ASSISTANT_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=messages,
        tools=tools or [],
        thinking={"type": "adaptive"},
        output_config={"effort": effort},
    )

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from accounts.models import Business

_current_business: ContextVar[Business | None] = ContextVar("current_business", default=None)


def get_current_business() -> Business | None:
    return _current_business.get()


def set_current_business(business: Business | None) -> None:
    _current_business.set(business)


@contextmanager
def tenant_context(business: Business | None) -> Iterator[None]:
    """Scope tenant-aware queries to ``business`` for the duration of the block.

    Use this in Celery tasks and management commands, where there is no
    request/middleware to set the tenant automatically.
    """

    token = _current_business.set(business)
    try:
        yield
    finally:
        _current_business.reset(token)

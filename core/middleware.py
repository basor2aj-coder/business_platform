from __future__ import annotations

from collections.abc import Callable

from django.http import HttpRequest, HttpResponse

from .context import set_current_business


class CurrentBusinessMiddleware:
    """Sets the request's tenant for the duration of the request.

    A staff user's business is the source of truth. Endpoints that serve
    unauthenticated customers (public booking links, webhooks) must resolve
    and set the tenant explicitly in their own view/task code — this
    middleware only handles the authenticated-staff case.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        business = None
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            business = getattr(user, "business", None)
        set_current_business(business)
        try:
            return self.get_response(request)
        finally:
            set_current_business(None)

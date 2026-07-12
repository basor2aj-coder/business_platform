from django.db import models

from .context import get_current_business


class TenantManager(models.Manager):
    """Scopes every query to the current request's business.

    Reads the tenant from a context variable set by
    ``core.middleware.CurrentBusinessMiddleware`` (or explicitly, e.g. in a
    Celery task via ``core.context.set_current_business``). If no tenant is
    set, returns an empty queryset rather than every tenant's data — a
    missing context should fail closed, not leak.
    """

    def get_queryset(self) -> models.QuerySet:
        business = get_current_business()
        if business is None:
            return super().get_queryset().none()
        return super().get_queryset().filter(business=business)

from django.db import models

from .managers import TenantManager


class TenantScopedModel(models.Model):
    """Base class for every model that belongs to one business.

    ``objects`` is tenant-scoped by default (see ``TenantManager``).
    ``all_objects`` is the unscoped manager — use it only for platform-level
    admin/support tooling that has an explicit, reviewed reason to see
    across tenants, never in a normal request or task code path.
    """

    business = models.ForeignKey(
        "accounts.Business",
        on_delete=models.CASCADE,
        related_name="%(class)ss",
    )

    objects = TenantManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True

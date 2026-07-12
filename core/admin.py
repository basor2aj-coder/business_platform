from django.contrib import admin

from .context import get_current_business


class TenantScopedAdmin(admin.ModelAdmin):
    """Base ``ModelAdmin`` for any ``TenantScopedModel``.

    Reads are already scoped correctly (the model's default manager is the
    tenant-aware ``objects``), but the add/edit *form* would otherwise render
    a plain, unscoped ``business`` field — letting staff pick or reassign any
    tenant's business. This hides that field and assigns it automatically
    from the current request's tenant instead.
    """

    exclude = ("business",)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.business = get_current_business()
        super().save_model(request, obj, form, change)

from django.contrib import admin

from core.admin import TenantScopedAdmin

from .models import Job


@admin.register(Job)
class JobAdmin(TenantScopedAdmin):
    list_display = (
        "service_type",
        "customer",
        "status",
        "assigned_to",
        "scheduled_start",
        "ai_suggested_slot",
    )
    list_filter = ("status", "ai_suggested_slot")
    search_fields = ("service_type", "customer__first_name", "customer__last_name")

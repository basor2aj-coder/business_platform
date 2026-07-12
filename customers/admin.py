from django.contrib import admin

from core.admin import TenantScopedAdmin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(TenantScopedAdmin):
    list_display = ("__str__", "phone_number", "email", "sms_opt_in", "created_at")
    search_fields = ("first_name", "last_name", "phone_number", "email")
    list_filter = ("sms_opt_in",)

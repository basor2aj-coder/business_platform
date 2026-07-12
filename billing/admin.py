from django.contrib import admin

from core.admin import TenantScopedAdmin

from .models import Invoice, Quote, QuoteLineItem


class QuoteLineItemInline(admin.TabularInline):
    model = QuoteLineItem
    extra = 1


@admin.register(Quote)
class QuoteAdmin(TenantScopedAdmin):
    list_display = ("__str__", "status", "ai_generated", "reviewed_by", "sent_at")
    list_filter = ("status", "ai_generated")
    inlines = [QuoteLineItemInline]


@admin.register(Invoice)
class InvoiceAdmin(TenantScopedAdmin):
    list_display = ("__str__", "status", "amount_due", "ai_generated", "sent_at", "paid_at")
    list_filter = ("status", "ai_generated")

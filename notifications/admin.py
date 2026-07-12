from django.contrib import admin

from .models import NotificationLog


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("customer", "kind", "sent_at")
    list_filter = ("kind",)
    readonly_fields = ("customer", "kind", "subject", "body", "sent_at", "business")

from django.contrib import admin

from core.admin import TenantScopedAdmin

from .models import Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("sender", "content", "created_at", "input_tokens", "output_tokens")
    can_delete = False


@admin.register(Conversation)
class ConversationAdmin(TenantScopedAdmin):
    list_display = ("__str__", "customer", "channel", "status", "updated_at")
    list_filter = ("channel", "status")
    inlines = [MessageInline]

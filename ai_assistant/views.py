from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import DetailView, ListView

from .models import Conversation


class ConversationListView(LoginRequiredMixin, ListView):
    model = Conversation
    template_name = "ai_assistant/conversation_list.html"
    context_object_name = "conversations"

    def get_queryset(self):
        return Conversation.objects.select_related("customer", "escalated_to")


class ConversationDetailView(LoginRequiredMixin, DetailView):
    model = Conversation
    template_name = "ai_assistant/conversation_detail.html"
    context_object_name = "conversation"

    def get_queryset(self):
        return Conversation.objects.select_related("customer", "escalated_to").prefetch_related("messages")

from django.urls import path

from .views import ConversationDetailView, ConversationListView

app_name = "ai_assistant"

urlpatterns = [
    path("", ConversationListView.as_view(), name="conversation-list"),
    path("<int:pk>/", ConversationDetailView.as_view(), name="conversation-detail"),
]

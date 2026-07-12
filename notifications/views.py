from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView

from .models import NotificationLog


class NotificationListView(LoginRequiredMixin, ListView):
    model = NotificationLog
    template_name = "notifications/notification_list.html"
    context_object_name = "notifications"

    def get_queryset(self):
        return NotificationLog.objects.select_related("customer")

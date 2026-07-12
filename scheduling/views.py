from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView

from .models import Job


class ScheduleListView(LoginRequiredMixin, ListView):
    model = Job
    template_name = "scheduling/schedule_list.html"
    context_object_name = "jobs"

    def get_queryset(self):
        return Job.objects.select_related("customer", "assigned_to")

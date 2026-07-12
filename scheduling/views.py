from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import ListView

from .models import Job


class ScheduleListView(LoginRequiredMixin, ListView):
    model = Job
    template_name = "scheduling/schedule_list.html"
    context_object_name = "jobs"

    def get_queryset(self):
        return Job.objects.select_related("customer", "assigned_to")


class JobConfirmView(LoginRequiredMixin, View):
    """Staff confirms a REQUESTED job (e.g. an AI-created tentative hold), moving it to SCHEDULED.

    ``Job.objects`` is tenant-scoped, so this 404s rather than leaks if a
    staff member somehow guesses another business's job id.
    """

    def post(self, request: HttpRequest, pk: int) -> HttpResponse:
        job = get_object_or_404(Job.objects.filter(status=Job.Status.REQUESTED), pk=pk)
        job.status = Job.Status.SCHEDULED
        job.save(update_fields=["status"])
        return redirect("scheduling:schedule-list")

from django.urls import path

from .views import JobConfirmView, ScheduleListView

app_name = "scheduling"

urlpatterns = [
    path("", ScheduleListView.as_view(), name="schedule-list"),
    path("<int:pk>/confirm/", JobConfirmView.as_view(), name="job-confirm"),
]

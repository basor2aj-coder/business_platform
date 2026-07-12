from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from notifications.views import TwilioInboundSMSView
from scheduling.api import JobViewSet

router = DefaultRouter()
router.register("jobs", JobViewSet, basename="job")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("api/", include(router.urls)),
    path("customers/", include("customers.urls")),
    path("billing/", include("billing.urls")),
    path("notifications/", include("notifications.urls")),
    path("ai-assistant/", include("ai_assistant.urls")),
    path("webhooks/twilio/sms/", TwilioInboundSMSView.as_view(), name="twilio-inbound-sms"),
    path("", include("scheduling.urls")),
]

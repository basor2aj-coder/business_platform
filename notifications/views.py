from __future__ import annotations

import logging

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import ListView

from accounts.models import Business
from ai_assistant.models import Conversation
from ai_assistant.tasks import task_handle_customer_message
from core.context import tenant_context
from customers.models import Customer

from .models import NotificationLog
from .tasks import is_opt_out_keyword, process_inbound_sms, send_opt_out_confirmation

logger = logging.getLogger(__name__)


class NotificationListView(LoginRequiredMixin, ListView):
    model = NotificationLog
    template_name = "notifications/notification_list.html"
    context_object_name = "notifications"

    def get_queryset(self):
        return NotificationLog.objects.select_related("customer")


def _twilio_signature_is_valid(request: HttpRequest) -> bool:
    """Validate the inbound request actually came from Twilio.

    Skipped when Twilio isn't configured (local/dev, dry-run) — mirrors the
    dry-run gate already used by ``notifications.tasks._dispatch_sms``.
    """

    if settings.NOTIFICATIONS_DRY_RUN or not settings.TWILIO_AUTH_TOKEN:
        return True

    from twilio.request_validator import RequestValidator

    validator = RequestValidator(settings.TWILIO_AUTH_TOKEN)
    signature = request.META.get("HTTP_X_TWILIO_SIGNATURE", "")
    url = request.build_absolute_uri()
    return validator.validate(url, request.POST.dict(), signature)


@method_decorator(csrf_exempt, name="dispatch")
class TwilioInboundSMSView(View):
    """Inbound SMS webhook: STOP-keyword opt-out, otherwise hands off to the AI booking assistant.

    Twilio can't send a Django session or CSRF token, so this view is
    unauthenticated by design and validates the request via Twilio's own
    request-signature scheme instead (see ``_twilio_signature_is_valid``).
    Every tenant-scoped lookup below happens only after the receiving number
    resolves to a specific ``Business`` — this is the one place in the app
    that must resolve tenancy from something other than the logged-in staff
    user (see ``core.middleware.CurrentBusinessMiddleware``).
    """

    def post(self, request: HttpRequest) -> HttpResponse:
        if not _twilio_signature_is_valid(request):
            return HttpResponseForbidden()

        to_number = request.POST.get("To", "")
        from_number = request.POST.get("From", "")
        body = request.POST.get("Body", "")

        business = Business.objects.filter(twilio_phone_number=to_number).first()
        if business is None:
            logger.warning("Inbound SMS to unrecognized number %s", to_number)
            return HttpResponse(status=200)

        with tenant_context(business):
            if is_opt_out_keyword(body):
                customer = process_inbound_sms(business, from_number, body)
                if customer is not None:
                    send_opt_out_confirmation(customer)
                return HttpResponse(status=200)

            customer, _created = Customer.objects.get_or_create(
                business=business,
                phone_number=from_number,
                defaults={"first_name": "", "sms_opt_in": True},
            )

            conversation = (
                Conversation.objects.filter(
                    customer=customer, status=Conversation.Status.AI_HANDLING
                )
                .order_by("-updated_at")
                .first()
            )
            if conversation is None:
                conversation = Conversation.objects.create(
                    business=business, customer=customer, channel=Conversation.Channel.SMS
                )

            task_handle_customer_message.delay(conversation.id, body)

        return HttpResponse(status=200)

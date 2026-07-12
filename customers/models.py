from django.db import models

from core.models import TenantScopedModel


class Customer(TenantScopedModel):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    phone_number = models.CharField(max_length=32, blank=True)
    service_address = models.TextField(blank=True)
    sms_opt_in = models.BooleanField(default=False)
    sms_opt_out_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["last_name", "first_name"]

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}".strip() or self.phone_number

    def opt_out_of_sms(self) -> None:
        from django.utils import timezone

        self.sms_opt_in = False
        self.sms_opt_out_at = timezone.now()
        self.save(update_fields=["sms_opt_in", "sms_opt_out_at"])

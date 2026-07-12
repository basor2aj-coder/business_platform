from django.db import models

from core.models import TenantScopedModel


class NotificationLog(TenantScopedModel):
    class Kind(models.TextChoices):
        SMS = "sms", "SMS"
        EMAIL = "email", "Email"

    customer = models.ForeignKey(
        "customers.Customer", on_delete=models.CASCADE, related_name="notifications"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at"]

    def __str__(self) -> str:
        return f"{self.kind} to {self.customer} at {self.sent_at:%Y-%m-%d %H:%M}"

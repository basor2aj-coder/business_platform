from django.contrib.auth.models import AbstractUser
from django.db import models


class Business(models.Model):
    """A tenant: one paying customer (an HVAC shop, a window-tint shop, ...)."""

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    service_area = models.CharField(max_length=255, blank=True)
    timezone = models.CharField(max_length=64, default="America/Chicago")
    business_hours = models.JSONField(default=dict, blank=True)
    service_catalog = models.JSONField(default=list, blank=True)
    stripe_account_id = models.CharField(max_length=255, blank=True)
    twilio_phone_number = models.CharField(max_length=32, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class User(AbstractUser):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        DISPATCHER = "dispatcher", "Dispatcher"
        TECHNICIAN = "technician", "Technician"

    business = models.ForeignKey(
        Business,
        on_delete=models.CASCADE,
        related_name="staff",
        null=True,
        blank=True,
        help_text="Null only for platform-level (non-tenant) accounts, e.g. superusers.",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.TECHNICIAN)
    phone_number = models.CharField(max_length=32, blank=True)

    def __str__(self) -> str:
        return self.get_full_name() or self.username

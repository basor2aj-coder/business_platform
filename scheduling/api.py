from rest_framework import viewsets

from core.context import get_current_business

from .models import Job
from .serializers import JobSerializer


class JobViewSet(viewsets.ModelViewSet):
    """Tenant-scoped by ``Job.objects`` — see ``core.managers.TenantManager``."""

    serializer_class = JobSerializer

    def get_queryset(self):
        return Job.objects.select_related("customer", "assigned_to")

    def perform_create(self, serializer):
        serializer.save(business=get_current_business())

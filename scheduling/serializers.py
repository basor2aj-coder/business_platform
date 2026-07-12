from rest_framework import serializers

from .models import Job


class JobSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.__str__", read_only=True)

    class Meta:
        model = Job
        fields = [
            "id",
            "customer",
            "customer_name",
            "assigned_to",
            "service_type",
            "status",
            "scheduled_start",
            "scheduled_end",
            "service_address",
            "notes",
            "ai_suggested_slot",
            "created_at",
        ]
        read_only_fields = ["id", "created_at", "customer_name"]

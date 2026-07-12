from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView

from .models import Customer


class CustomerListView(LoginRequiredMixin, ListView):
    model = Customer
    template_name = "customers/customer_list.html"
    context_object_name = "customers"

    def get_queryset(self):
        return Customer.objects.prefetch_related("jobs")

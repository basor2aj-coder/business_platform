from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView

from .models import Invoice, Quote


class QuoteListView(LoginRequiredMixin, ListView):
    model = Quote
    template_name = "billing/quote_list.html"
    context_object_name = "quotes"

    def get_queryset(self):
        return Quote.objects.select_related("customer", "reviewed_by").prefetch_related("line_items")


class InvoiceListView(LoginRequiredMixin, ListView):
    model = Invoice
    template_name = "billing/invoice_list.html"
    context_object_name = "invoices"

    def get_queryset(self):
        return Invoice.objects.select_related("customer", "reviewed_by")

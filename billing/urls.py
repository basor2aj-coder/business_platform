from django.urls import path

from .views import InvoiceListView, QuoteListView

app_name = "billing"

urlpatterns = [
    path("quotes/", QuoteListView.as_view(), name="quote-list"),
    path("invoices/", InvoiceListView.as_view(), name="invoice-list"),
]

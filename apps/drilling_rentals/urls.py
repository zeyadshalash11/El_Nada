from django.urls import path
from .views import RentalContractListView, RentalContractDetailView, DrillingToolListView, MobilizationTicketPrintView

app_name = 'drilling_rentals'

urlpatterns = [
    path('contracts/', RentalContractListView.as_view(), name='contract_list'),
    path('contracts/<int:pk>/', RentalContractDetailView.as_view(), name='contract_detail'),
    path('tools/', DrillingToolListView.as_view(), name='tool_list'),
    path('tickets/<int:pk>/print/', MobilizationTicketPrintView.as_view(), name='ticket_print'),
]


from django.urls import path
from .views import FreeZoneShipmentListView, DispatchManifestListView, DispatchManifestDetailView

app_name = 'logistics_freight'

urlpatterns = [
    path('shipments/', FreeZoneShipmentListView.as_view(), name='shipment_list'),
    path('manifests/', DispatchManifestListView.as_view(), name='manifest_list'),
    path('manifests/<int:pk>/', DispatchManifestDetailView.as_view(), name='manifest_detail'),
]

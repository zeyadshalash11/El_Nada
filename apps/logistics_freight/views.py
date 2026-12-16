from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Sum, Count, Q
from django.views.generic import ListView, DetailView
from .models import FreeZoneShipment, DispatchManifest


class FreeZoneShipmentListView(LoginRequiredMixin, ListView):
    model = FreeZoneShipment
    template_name = 'logistics_freight/shipment_list.html'
    context_object_name = 'shipments'
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset()
        search = self.request.GET.get('search', '').strip()
        port = self.request.GET.get('port', '').strip()
        status = self.request.GET.get('status', '').strip()
        if search:
            qs = qs.filter(
                Q(bill_of_lading__icontains=search) |
                Q(customs_declaration_number__icontains=search) |
                Q(container_number__icontains=search) |
                Q(shipper__icontains=search) |
                Q(goods_description__icontains=search)
            )
        if port:
            qs = qs.filter(port_of_entry=port)
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['ports'] = FreeZoneShipment.PortOfEntry.choices
        context['status_choices'] = FreeZoneShipment.ShipmentStatus.choices
        context['total_declared_value'] = FreeZoneShipment.objects.aggregate(
            total=Sum('declared_value_usd')
        )['total'] or 0
        context['cleared_count'] = FreeZoneShipment.objects.filter(
            status=FreeZoneShipment.ShipmentStatus.CLEARED_TO_FREE_ZONE
        ).count()
        context['in_progress_count'] = FreeZoneShipment.objects.filter(
            status__in=[
                FreeZoneShipment.ShipmentStatus.PORT_CUSTOMS_HOLD,
                FreeZoneShipment.ShipmentStatus.INSPECTION_IN_PROGRESS
            ]
        ).count()
        return context


class DispatchManifestListView(LoginRequiredMixin, ListView):
    model = DispatchManifest
    template_name = 'logistics_freight/manifest_list.html'
    context_object_name = 'manifests'
    paginate_by = 25

    def get_queryset(self):
        qs = super().get_queryset().select_related('shipment')
        search = self.request.GET.get('search', '').strip()
        region = self.request.GET.get('region', '').strip()
        status = self.request.GET.get('status', '').strip()
        if search:
            qs = qs.filter(
                Q(manifest_number__icontains=search) |
                Q(destination_field__icontains=search) |
                Q(carrier_name__icontains=search) |
                Q(transit_permit_number__icontains=search) |
                Q(driver_name__icontains=search) |
                Q(vehicle_plate__icontains=search) |
                Q(cargo_summary__icontains=search)
            )
        if region:
            qs = qs.filter(destination_region=region)
        if status:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['regions'] = DispatchManifest.DestinationRegion.choices
        context['status_choices'] = DispatchManifest.ManifestStatus.choices
        context['dispatched_count'] = DispatchManifest.objects.filter(
            status=DispatchManifest.ManifestStatus.DISPATCHED
        ).count()
        context['arrived_count'] = DispatchManifest.objects.filter(
            status=DispatchManifest.ManifestStatus.ARRIVED
        ).count()
        return context


class DispatchManifestDetailView(LoginRequiredMixin, DetailView):
    model = DispatchManifest
    template_name = 'logistics_freight/manifest_detail.html'
    context_object_name = 'manifest'

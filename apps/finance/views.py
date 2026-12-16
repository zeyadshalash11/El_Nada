"""
apps/finance/views.py

Financial Management & FinOps Standalone Frontend Views for Al Nada ERP.
Provides full frontend CRUD workflows across all 8 commercial service streams:
1. Equipment Rental Invoicing (BackToBackDeal - EQUIPMENT_SUBLEASE)
2. Manpower Supply Billing (TimesheetEntry - 1.5x Overtime Engine)
3. Transport by Trip Billing (TripTicket - Fixed Trip Vouchers)
4. Liquid Hauling by KM Billing (TripTicket - Odometer Delta & KM Tariffs)
5. Site Maintenance Billing (BackToBackDeal - Service Packages)
6. Spare Parts Drop-Ship Supply (PassThroughSupply - Stock Neutrality)
7. Client Invoicing & Receivables (ClientInvoice - Tax & Aging Engine)
8. Supplier Payables (SupplierBill - AP & PO Pairing)

Complies with Al Nada Design Standards:
- Zero redirects to /admin/ for standard non-staff operators
- JSON hydration endpoint on GET ?format=json for Alpine.js modal prefill
- ProtectedError intercept falling back to soft status cancellation
- FinanceAuditFormMixin for automatic user auditing (created_by, updated_by)
"""
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Avg, Count, F, ProtectedError, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from apps.finance.models import (
    BackToBackDeal,
    Client,
    ClientInvoice,
    ContractSchedule,
    CustodyExpenseLine,
    CustodyLiquidation,
    InvoiceLineItem,
    PassThroughSupply,
    Project,
    Site,
    SiteCustodyFloat,
    Supplier,
    SupplierBill,
    SupplierBillLineItem,
    TimesheetEntry,
    TripTicket,
)
from apps.finance.forms import (
    EquipmentRentalDealForm,
    ManpowerTimesheetForm,
    TripTransportForm,
    LiquidHaulingForm,
    SiteMaintenanceForm,
    PassThroughSupplyForm,
    ClientInvoiceForm,
    SupplierBillForm,
    InvoiceLineItemForm,
    SupplierBillLineItemForm,
    SiteCustodyFloatForm,
    CustodyLiquidationForm,
    CustodyExpenseLineForm,
)


# ==============================================================================
# Base Audit & Form Mixin
# ==============================================================================

class FinanceAuditFormMixin:
    """
    Mixin for Financial Management CRUD forms:
    - Auto-assigns created_by on creation (if AuditModel)
    - Auto-assigns updated_by on create/update (if AuditModel)
    - Dispatches user flash toast messages
    - Supports JSON response for AJAX modals
    """
    entity_label = "Record"
    success_redirect_url = None

    def form_valid(self, form):
        instance = form.save(commit=False)
        if not instance.pk and hasattr(instance, 'created_by') and not instance.created_by:
            instance.created_by = self.request.user
        if hasattr(instance, 'updated_by'):
            instance.updated_by = self.request.user
        instance.save()
        form.save_m2m()

        messages.success(
            self.request,
            f"{self.entity_label} '{instance}' was successfully saved."
        )

        is_json = (
            self.request.headers.get('x-requested-with') == 'XMLHttpRequest' or
            'application/json' in self.request.headers.get('Accept', '')
        )
        if is_json:
            return JsonResponse({'status': 'ok', 'id': instance.pk, 'label': str(instance)})

        return redirect(self.get_success_url())

    def form_invalid(self, form):
        for field, errors in form.errors.items():
            field_name = field.replace('_', ' ').title() if field != '__all__' else 'Error'
            messages.error(self.request, f"{field_name}: {', '.join(errors)}")

        is_json = (
            self.request.headers.get('x-requested-with') == 'XMLHttpRequest' or
            'application/json' in self.request.headers.get('Accept', '')
        )
        if is_json:
            return JsonResponse({'status': 'error', 'errors': form.errors}, status=400)

        return super().form_invalid(form)


# ==============================================================================
# 0. Finance Command Dashboard View
# ==============================================================================

class FinanceDashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'finance/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Financial Management & FinOps Command'

        client_inv_agg = ClientInvoice.objects.aggregate(total=Sum('total_amount'))
        supplier_bill_agg = SupplierBill.objects.aggregate(total=Sum('total_amount'))
        custody_float_agg = SiteCustodyFloat.objects.aggregate(total=Sum('advance_amount'))

        b2b_deals = list(BackToBackDeal.objects.all())
        total_b2b_revenue = sum((d.client_revenue for d in b2b_deals), Decimal('0.00'))
        total_b2b_cost = sum((d.supplier_cost for d in b2b_deals), Decimal('0.00'))
        total_b2b_profit = total_b2b_revenue - total_b2b_cost

        # 8 Commercial Service Stream Metrics
        equipment_deals = BackToBackDeal.objects.filter(deal_type='EQUIPMENT_SUBLEASE')
        manpower_entries = TimesheetEntry.objects.all()
        trips_qs = TripTicket.objects.exclude(cargo_type__in=['CRUDE_OIL', 'DRILLING_WATER', 'POTABLE_WATER'])
        liquid_qs = TripTicket.objects.filter(cargo_type__in=['CRUDE_OIL', 'DRILLING_WATER', 'POTABLE_WATER'])
        maintenance_deals = BackToBackDeal.objects.filter(
            Q(deal_number__startswith='MNT') |
            Q(title__icontains='maintenance') |
            Q(title__icontains='overhaul') |
            Q(title__icontains='service')
        )
        equipment_deals = BackToBackDeal.objects.filter(deal_type='EQUIPMENT_SUBLEASE').exclude(
            id__in=maintenance_deals.values_list('id', flat=True)
        )
        spare_parts_qs = PassThroughSupply.objects.all()

        equipment_rev = sum((d.client_revenue for d in equipment_deals), Decimal('0.00'))
        equipment_prof = sum((d.calculate_gross_profit() for d in equipment_deals), Decimal('0.00'))
        manpower_billable = sum((ts.calculate_billable_amount() for ts in manpower_entries), Decimal('0.00'))
        transport_rev = trips_qs.aggregate(total=Sum('base_trip_charge'))['total'] or Decimal('0.00')
        liquid_rev = sum((t.calculate_trip_cost() for t in liquid_qs), Decimal('0.00'))
        liquid_km = liquid_qs.aggregate(total=Sum('distance_km'))['total'] or Decimal('0.00')
        maintenance_rev = sum((d.client_revenue for d in maintenance_deals), Decimal('0.00'))
        maintenance_prof = sum((d.calculate_gross_profit() for d in maintenance_deals), Decimal('0.00'))
        spare_parts_rev = sum((p.client_total_price for p in spare_parts_qs), Decimal('0.00'))
        spare_parts_prof = sum((p.calculate_gross_profit() for p in spare_parts_qs), Decimal('0.00'))

        context.update({
            'total_invoiced_usd': client_inv_agg['total'] or Decimal('0.00'),
            'total_bills_usd': supplier_bill_agg['total'] or Decimal('0.00'),
            'total_custody_advances': custody_float_agg['total'] or Decimal('0.00'),
            'total_b2b_profit': total_b2b_profit,
            'client_invoices_count': ClientInvoice.objects.count(),
            'client_invoices_paid_count': ClientInvoice.objects.filter(status='PAID').count(),
            'supplier_bills_count': SupplierBill.objects.count(),
            'supplier_bills_pending_count': SupplierBill.objects.filter(status='PENDING').count(),
            'active_deals_count': BackToBackDeal.objects.filter(status='ACTIVE').count(),
            'total_deals_count': len(b2b_deals),
            'active_floats_count': SiteCustodyFloat.objects.filter(status='ACTIVE').count(),
            'liquidations_count': CustodyLiquidation.objects.count(),
            'pass_through_count': spare_parts_qs.count(),
            'active_schedules_count': ContractSchedule.objects.filter(is_active=True).count(),

            # 8 Dedicated Streams Live Stats & Financials
            'equipment_count': equipment_deals.count(),
            'equipment_active': equipment_deals.filter(status='ACTIVE').count(),
            'equipment_rev': equipment_rev,
            'equipment_prof': equipment_prof,

            'manpower_count': manpower_entries.count(),
            'manpower_unbilled': manpower_entries.filter(is_billed=False).count(),
            'manpower_billable': manpower_billable,

            'transport_trips_count': trips_qs.count(),
            'transport_unbilled': trips_qs.filter(is_billed=False).count(),
            'transport_rev': transport_rev,

            'liquid_hauling_count': liquid_qs.count(),
            'liquid_unbilled': liquid_qs.filter(is_billed=False).count(),
            'liquid_rev': liquid_rev,
            'liquid_km': liquid_km,

            'maintenance_count': maintenance_deals.count(),
            'maintenance_active': maintenance_deals.filter(status='ACTIVE').count(),
            'maintenance_rev': maintenance_rev,
            'maintenance_prof': maintenance_prof,

            'spare_parts_count': spare_parts_qs.count(),
            'spare_parts_delivered': spare_parts_qs.filter(status='DELIVERED_TO_SITE').count(),
            'spare_parts_rev': spare_parts_rev,
            'spare_parts_prof': spare_parts_prof,

            'recent_invoices': ClientInvoice.objects.select_related('client', 'project').order_by('-issue_date')[:6],
            'recent_deals': BackToBackDeal.objects.select_related('client', 'supplier').order_by('-created_at')[:6],
            'recent_timesheets': TimesheetEntry.objects.select_related('client', 'site').order_by('-date')[:5],
            'recent_trips': TripTicket.objects.select_related('client', 'site').order_by('-departure_date')[:5],
            'recent_liquidations': CustodyLiquidation.objects.select_related('custody_float').order_by('-liquidation_date')[:6],
        })
        return context


# ==============================================================================
# Stream 1: Equipment Rental Invoicing Views
# ==============================================================================

class EquipmentRentalContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'deals' not in context:
            qs = BackToBackDeal.objects.filter(
                deal_type='EQUIPMENT_SUBLEASE'
            ).select_related('client', 'supplier', 'project', 'site')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()

            if q:
                qs = qs.filter(
                    Q(deal_number__icontains=q) |
                    Q(title__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(supplier__name__icontains=q) |
                    Q(site__name__icontains=q)
                )
            if status:
                qs = qs.filter(status=status)
            if client_id:
                qs = qs.filter(client_id=client_id)

            context['deals'] = qs.order_by('-created_at')[:20]

        if 'form' not in context:
            context['form'] = EquipmentRentalDealForm()

        all_rentals = BackToBackDeal.objects.filter(deal_type='EQUIPMENT_SUBLEASE')
        total_rev = all_rentals.aggregate(total=Sum('client_revenue'))['total'] or Decimal('0.00')
        total_cost = all_rentals.aggregate(total=Sum('supplier_cost'))['total'] or Decimal('0.00')
        total_profit = total_rev - total_cost
        avg_margin = ((total_profit / total_rev) * Decimal('100.00')).quantize(Decimal('0.01')) if total_rev > 0 else Decimal('0.00')

        context.update({
            'clients': Client.objects.all().order_by('name'),
            'suppliers': Supplier.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_rentals.count(),
            'active_count': all_rentals.filter(status='ACTIVE').count(),
            'total_revenue': total_rev,
            'total_cost': total_cost,
            'total_profit': total_profit,
            'avg_margin': avg_margin,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
        })
        return context


class EquipmentRentalListView(LoginRequiredMixin, EquipmentRentalContextMixin, ListView):
    model = BackToBackDeal
    template_name = 'finance/equipment_rentals.html'
    context_object_name = 'deals'
    paginate_by = 20

    def get_queryset(self):
        qs = BackToBackDeal.objects.filter(
            deal_type='EQUIPMENT_SUBLEASE'
        ).select_related('client', 'supplier', 'project', 'site')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()

        if q:
            qs = qs.filter(
                Q(deal_number__icontains=q) |
                Q(title__icontains=q) |
                Q(client__name__icontains=q) |
                Q(supplier__name__icontains=q) |
                Q(site__name__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)
        if client_id:
            qs = qs.filter(client_id=client_id)

        return qs.order_by('-created_at')


class EquipmentRentalCreateView(LoginRequiredMixin, EquipmentRentalContextMixin, FinanceAuditFormMixin, CreateView):
    model = BackToBackDeal
    form_class = EquipmentRentalDealForm
    template_name = 'finance/equipment_rentals.html'
    entity_label = "Equipment Rental Deal"

    def form_valid(self, form):
        form.instance.deal_type = 'EQUIPMENT_SUBLEASE'
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('finance:equipment_rentals_list')


class EquipmentRentalUpdateView(LoginRequiredMixin, EquipmentRentalContextMixin, FinanceAuditFormMixin, UpdateView):
    model = BackToBackDeal
    form_class = EquipmentRentalDealForm
    template_name = 'finance/equipment_rentals.html'
    entity_label = "Equipment Rental Deal"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            deal = self.get_object()
            return JsonResponse({
                'id': deal.pk,
                'deal_number': deal.deal_number,
                'title': deal.title,
                'client': deal.client_id,
                'supplier': deal.supplier_id,
                'project': deal.project_id,
                'site': deal.site_id,
                'deal_type': deal.deal_type,
                'client_revenue': str(deal.client_revenue),
                'supplier_cost': str(deal.supplier_cost),
                'currency': deal.currency,
                'exchange_rate': str(deal.exchange_rate),
                'status': deal.status,
                'notes': deal.notes,
                'gross_profit': str(deal.calculate_gross_profit()),
                'profit_margin': str(deal.calculate_profit_margin()),
            })
        return redirect('finance:equipment_rentals_list')

    def get_success_url(self):
        return reverse('finance:equipment_rentals_list')


class EquipmentRentalDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        deal = get_object_or_404(BackToBackDeal, pk=pk)
        action = request.POST.get('action', 'cancel')

        if action == 'hard_delete':
            try:
                name = str(deal)
                deal.delete()
                messages.success(request, f"Equipment rental deal '{name}' was permanently deleted.")
            except ProtectedError as e:
                deal.status = 'CANCELLED'
                deal.updated_by = request.user
                deal.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete deal because it is referenced by {len(e.protected_objects)} "
                    f"associated record(s). Deal status was set to Cancelled instead."
                )
        else:
            deal.status = 'CANCELLED'
            deal.updated_by = request.user
            deal.save()
            messages.success(request, f"Equipment rental deal '{deal.deal_number}' was cancelled.")

        return redirect('finance:equipment_rentals_list')


# ==============================================================================
# Stream 2: Manpower Supply Billing Views
# ==============================================================================

class ManpowerSupplyContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'timesheets' not in context:
            qs = TimesheetEntry.objects.select_related('client', 'project', 'site', 'invoice')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()

            if q:
                qs = qs.filter(
                    Q(entry_number__icontains=q) |
                    Q(employee_name__icontains=q) |
                    Q(role_title__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(site__name__icontains=q)
                )
            if status == 'billed':
                qs = qs.filter(is_billed=True)
            elif status == 'unbilled':
                qs = qs.filter(is_billed=False)
            if client_id:
                qs = qs.filter(client_id=client_id)

            context['timesheets'] = qs.order_by('-date', 'entry_number')[:20]

        if 'form' not in context:
            context['form'] = ManpowerTimesheetForm()

        all_ts = TimesheetEntry.objects.all()
        total_reg = all_ts.aggregate(total=Sum('hours_regular'))['total'] or Decimal('0.00')
        total_ot = all_ts.aggregate(total=Sum('hours_overtime'))['total'] or Decimal('0.00')

        context.update({
            'clients': Client.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_ts.count(),
            'billed_count': all_ts.filter(is_billed=True).count(),
            'unbilled_count': all_ts.filter(is_billed=False).count(),
            'total_regular_hours': total_reg,
            'total_overtime_hours': total_ot,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
        })
        return context


class ManpowerSupplyListView(LoginRequiredMixin, ManpowerSupplyContextMixin, ListView):
    model = TimesheetEntry
    template_name = 'finance/manpower_supply.html'
    context_object_name = 'timesheets'
    paginate_by = 20

    def get_queryset(self):
        qs = TimesheetEntry.objects.select_related('client', 'project', 'site', 'invoice')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()

        if q:
            qs = qs.filter(
                Q(entry_number__icontains=q) |
                Q(employee_name__icontains=q) |
                Q(role_title__icontains=q) |
                Q(client__name__icontains=q) |
                Q(site__name__icontains=q)
            )
        if status == 'billed':
            qs = qs.filter(is_billed=True)
        elif status == 'unbilled':
            qs = qs.filter(is_billed=False)
        if client_id:
            qs = qs.filter(client_id=client_id)

        return qs.order_by('-date', 'entry_number')


class ManpowerSupplyCreateView(LoginRequiredMixin, ManpowerSupplyContextMixin, FinanceAuditFormMixin, CreateView):
    model = TimesheetEntry
    form_class = ManpowerTimesheetForm
    template_name = 'finance/manpower_supply.html'
    entity_label = "Timesheet Entry"

    def get_success_url(self):
        return reverse('finance:manpower_supply_list')


class ManpowerSupplyUpdateView(LoginRequiredMixin, ManpowerSupplyContextMixin, FinanceAuditFormMixin, UpdateView):
    model = TimesheetEntry
    form_class = ManpowerTimesheetForm
    template_name = 'finance/manpower_supply.html'
    entity_label = "Timesheet Entry"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            ts = self.get_object()
            return JsonResponse({
                'id': ts.pk,
                'entry_number': ts.entry_number,
                'employee_name': ts.employee_name,
                'role_title': ts.role_title,
                'date': ts.date.isoformat() if ts.date else '',
                'hours_regular': str(ts.hours_regular),
                'hours_overtime': str(ts.hours_overtime),
                'day_rate': str(ts.day_rate),
                'hourly_rate': str(ts.hourly_rate),
                'client': ts.client_id,
                'project': ts.project_id,
                'site': ts.site_id,
                'is_billed': ts.is_billed,
                'billable_amount': str(ts.calculate_billable_amount()),
            })
        return redirect('finance:manpower_supply_list')

    def form_valid(self, form):
        if self.object.is_billed:
            messages.error(self.request, "Cannot update a timesheet entry that has already been billed.")
            return redirect('finance:manpower_supply_list')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('finance:manpower_supply_list')


class ManpowerSupplyDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        ts = get_object_or_404(TimesheetEntry, pk=pk)
        if ts.is_billed:
            messages.error(
                request,
                f"Cannot delete timesheet '{ts.entry_number}' because it is billed on an invoice."
            )
            return redirect('finance:manpower_supply_list')

        try:
            name = str(ts)
            ts.delete()
            messages.success(request, f"Timesheet entry '{name}' was deleted.")
        except ProtectedError:
            messages.warning(
                request,
                f"Cannot delete timesheet '{ts.entry_number}' because it is protected by associated records."
            )

        return redirect('finance:manpower_supply_list')


# ==============================================================================
# Stream 3: Transport by Trip Billing Views
# ==============================================================================

class TransportTripContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'trip_tickets' not in context:
            qs = TripTicket.objects.filter(
                cargo_type__in=['TUBULARS', 'HEAVY_EQUIPMENT']
            ).select_related('client', 'project', 'site', 'invoice', 'dispatch_manifest')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()

            if q:
                qs = qs.filter(
                    Q(ticket_number__icontains=q) |
                    Q(origin__icontains=q) |
                    Q(destination__icontains=q) |
                    Q(driver_name__icontains=q) |
                    Q(truck_plate__icontains=q) |
                    Q(client__name__icontains=q)
                )
            if status == 'billed':
                qs = qs.filter(is_billed=True)
            elif status == 'unbilled':
                qs = qs.filter(is_billed=False)
            if client_id:
                qs = qs.filter(client_id=client_id)

            context['trip_tickets'] = qs.order_by('-departure_date', 'ticket_number')[:20]

        if 'form' not in context:
            context['form'] = TripTransportForm()

        all_trips = TripTicket.objects.filter(cargo_type__in=['TUBULARS', 'HEAVY_EQUIPMENT'])
        total_rev = all_trips.aggregate(total=Sum('base_trip_charge'))['total'] or Decimal('0.00')

        context.update({
            'trips': context.get('trip_tickets'),
            'clients': Client.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_trips.count(),
            'total_trips_count': all_trips.count(),
            'billed_count': all_trips.filter(is_billed=True).count(),
            'unbilled_count': all_trips.filter(is_billed=False).count(),
            'total_trip_charges': total_rev,
            'total_flat_revenue': total_rev,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
        })
        return context


class TransportTripListView(LoginRequiredMixin, TransportTripContextMixin, ListView):
    model = TripTicket
    template_name = 'finance/transport_trips.html'
    context_object_name = 'trip_tickets'
    paginate_by = 20

    def get_queryset(self):
        qs = TripTicket.objects.filter(
            cargo_type__in=['TUBULARS', 'HEAVY_EQUIPMENT']
        ).select_related('client', 'project', 'site', 'invoice', 'dispatch_manifest')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()

        if q:
            qs = qs.filter(
                Q(ticket_number__icontains=q) |
                Q(origin__icontains=q) |
                Q(destination__icontains=q) |
                Q(driver_name__icontains=q) |
                Q(truck_plate__icontains=q) |
                Q(client__name__icontains=q)
            )
        if status == 'billed':
            qs = qs.filter(is_billed=True)
        elif status == 'unbilled':
            qs = qs.filter(is_billed=False)
        if client_id:
            qs = qs.filter(client_id=client_id)

        return qs.order_by('-departure_date', 'ticket_number')


class TransportTripCreateView(LoginRequiredMixin, TransportTripContextMixin, FinanceAuditFormMixin, CreateView):
    model = TripTicket
    form_class = TripTransportForm
    template_name = 'finance/transport_trips.html'
    entity_label = "Trip Transport Voucher"

    def form_valid(self, form):
        form.instance.distance_km = Decimal('0.00')
        form.instance.rate_per_km = Decimal('0.00')
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('finance:transport_trips_list')


class TransportTripUpdateView(LoginRequiredMixin, TransportTripContextMixin, FinanceAuditFormMixin, UpdateView):
    model = TripTicket
    form_class = TripTransportForm
    template_name = 'finance/transport_trips.html'
    entity_label = "Trip Transport Voucher"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            tt = self.get_object()
            return JsonResponse({
                'id': tt.pk,
                'ticket_number': tt.ticket_number,
                'client': tt.client_id,
                'project': tt.project_id,
                'site': tt.site_id,
                'origin': tt.origin,
                'destination': tt.destination,
                'departure_date': tt.departure_date.isoformat() if tt.departure_date else '',
                'arrival_date': tt.arrival_date.isoformat() if tt.arrival_date else '',
                'cargo_type': tt.cargo_type,
                'truck_plate': tt.truck_plate,
                'driver_name': tt.driver_name,
                'base_trip_charge': str(tt.base_trip_charge),
                'is_billed': tt.is_billed,
                'total_trip_cost': str(tt.calculate_trip_cost()),
            })
        return redirect('finance:transport_trips_list')

    def get_success_url(self):
        return reverse('finance:transport_trips_list')


class TransportTripDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        tt = get_object_or_404(TripTicket, pk=pk)
        if tt.is_billed:
            messages.error(
                request,
                f"Cannot delete trip voucher '{tt.ticket_number}' because it has been billed on an invoice."
            )
            return redirect('finance:transport_trips_list')

        try:
            name = str(tt)
            tt.delete()
            messages.success(request, f"Trip transport voucher '{name}' was deleted.")
        except ProtectedError:
            messages.warning(
                request,
                f"Cannot delete voucher '{tt.ticket_number}' because it is protected by associated records."
            )

        return redirect('finance:transport_trips_list')


# Aliases for Stream 3
TransportTripsListView = TransportTripListView
TransportTripsCreateView = TransportTripCreateView
TransportTripsUpdateView = TransportTripUpdateView
TransportTripsDeleteView = TransportTripDeleteView


# ==============================================================================
# Stream 4: Liquid Hauling by KM Billing Views
# ==============================================================================

class LiquidHaulingContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'liquid_tickets' not in context:
            qs = TripTicket.objects.filter(
                cargo_type__in=['CRUDE_OIL', 'DRILLING_WATER', 'POTABLE_WATER']
            ).select_related('client', 'project', 'site', 'invoice')
            q = self.request.GET.get('q', '').strip()
            cargo = self.request.GET.get('cargo', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()

            if q:
                qs = qs.filter(
                    Q(ticket_number__icontains=q) |
                    Q(origin__icontains=q) |
                    Q(destination__icontains=q) |
                    Q(driver_name__icontains=q) |
                    Q(truck_plate__icontains=q) |
                    Q(client__name__icontains=q)
                )
            if cargo:
                qs = qs.filter(cargo_type=cargo)
            if status == 'billed':
                qs = qs.filter(is_billed=True)
            elif status == 'unbilled':
                qs = qs.filter(is_billed=False)
            if client_id:
                qs = qs.filter(client_id=client_id)

            context['liquid_tickets'] = qs.order_by('-departure_date', 'ticket_number')[:20]

        if 'form' not in context:
            context['form'] = LiquidHaulingForm()

        all_liquid = TripTicket.objects.filter(cargo_type__in=['CRUDE_OIL', 'DRILLING_WATER', 'POTABLE_WATER'])
        total_dist = all_liquid.aggregate(total=Sum('distance_km'))['total'] or Decimal('0.00')

        context.update({
            'hauls': context.get('liquid_tickets'),
            'clients': Client.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_liquid.count(),
            'billed_count': all_liquid.filter(is_billed=True).count(),
            'unbilled_count': all_liquid.filter(is_billed=False).count(),
            'total_distance_km': total_dist,
            'total_km_hauled': total_dist,
            'search_query': self.request.GET.get('q', '').strip(),
            'selected_cargo': self.request.GET.get('cargo', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
        })
        return context


class LiquidHaulingListView(LoginRequiredMixin, LiquidHaulingContextMixin, ListView):
    model = TripTicket
    template_name = 'finance/liquid_hauling.html'
    context_object_name = 'liquid_tickets'
    paginate_by = 20

    def get_queryset(self):
        qs = TripTicket.objects.filter(
            cargo_type__in=['CRUDE_OIL', 'DRILLING_WATER', 'POTABLE_WATER']
        ).select_related('client', 'project', 'site', 'invoice')
        q = self.request.GET.get('q', '').strip()
        cargo = self.request.GET.get('cargo', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()

        if q:
            qs = qs.filter(
                Q(ticket_number__icontains=q) |
                Q(origin__icontains=q) |
                Q(destination__icontains=q) |
                Q(driver_name__icontains=q) |
                Q(truck_plate__icontains=q) |
                Q(client__name__icontains=q)
            )
        if cargo:
            qs = qs.filter(cargo_type=cargo)
        if status == 'billed':
            qs = qs.filter(is_billed=True)
        elif status == 'unbilled':
            qs = qs.filter(is_billed=False)
        if client_id:
            qs = qs.filter(client_id=client_id)

        return qs.order_by('-departure_date', 'ticket_number')


class LiquidHaulingCreateView(LoginRequiredMixin, LiquidHaulingContextMixin, FinanceAuditFormMixin, CreateView):
    model = TripTicket
    form_class = LiquidHaulingForm
    template_name = 'finance/liquid_hauling.html'
    entity_label = "Liquid Hauling Ticket"

    def get_success_url(self):
        return reverse('finance:liquid_hauling_list')


class LiquidHaulingUpdateView(LoginRequiredMixin, LiquidHaulingContextMixin, FinanceAuditFormMixin, UpdateView):
    model = TripTicket
    form_class = LiquidHaulingForm
    template_name = 'finance/liquid_hauling.html'
    entity_label = "Liquid Hauling Ticket"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            tt = self.get_object()
            return JsonResponse({
                'id': tt.pk,
                'ticket_number': tt.ticket_number,
                'client': tt.client_id,
                'project': tt.project_id,
                'site': tt.site_id,
                'origin': tt.origin,
                'destination': tt.destination,
                'departure_date': tt.departure_date.isoformat() if tt.departure_date else '',
                'arrival_date': tt.arrival_date.isoformat() if tt.arrival_date else '',
                'cargo_type': tt.cargo_type,
                'truck_plate': tt.truck_plate,
                'driver_name': tt.driver_name,
                'start_odometer_km': str(tt.start_odometer_km),
                'end_odometer_km': str(tt.end_odometer_km),
                'distance_km': str(tt.distance_km),
                'rate_per_km': str(tt.rate_per_km),
                'base_trip_charge': str(tt.base_trip_charge),
                'is_billed': tt.is_billed,
                'total_trip_cost': str(tt.calculate_trip_cost()),
            })
        return redirect('finance:liquid_hauling_list')

    def get_success_url(self):
        return reverse('finance:liquid_hauling_list')


class LiquidHaulingDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        tt = get_object_or_404(TripTicket, pk=pk)
        if tt.is_billed:
            messages.error(
                request,
                f"Cannot delete tanker ticket '{tt.ticket_number}' because it has been billed on an invoice."
            )
            return redirect('finance:liquid_hauling_list')

        try:
            name = str(tt)
            tt.delete()
            messages.success(request, f"Liquid hauling ticket '{name}' was deleted.")
        except ProtectedError:
            messages.warning(
                request,
                f"Cannot delete ticket '{tt.ticket_number}' because it is protected by associated records."
            )

        return redirect('finance:liquid_hauling_list')


# ==============================================================================
# Stream 5: Site Maintenance Billing Views
# ==============================================================================

class SiteMaintenanceContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'maintenance_deals' not in context:
            qs = BackToBackDeal.objects.filter(
                Q(deal_type='EQUIPMENT_SUBLEASE') | Q(deal_type='FREIGHT_SUBCONTRACT')
            ).select_related('client', 'supplier', 'project', 'site')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()

            if q:
                qs = qs.filter(
                    Q(deal_number__icontains=q) |
                    Q(title__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(supplier__name__icontains=q) |
                    Q(site__name__icontains=q)
                )
            if status:
                qs = qs.filter(status=status)
            if client_id:
                qs = qs.filter(client_id=client_id)

            context['maintenance_deals'] = qs.order_by('-created_at')[:20]

        if 'form' not in context:
            context['form'] = SiteMaintenanceForm()

        all_maint = BackToBackDeal.objects.filter(
            Q(deal_type='EQUIPMENT_SUBLEASE') | Q(deal_type='FREIGHT_SUBCONTRACT')
        )
        total_rev = all_maint.aggregate(total=Sum('client_revenue'))['total'] or Decimal('0.00')
        total_cost = all_maint.aggregate(total=Sum('supplier_cost'))['total'] or Decimal('0.00')
        total_profit = total_rev - total_cost
        avg_margin = ((total_profit / total_rev) * Decimal('100.00')).quantize(Decimal('0.01')) if total_rev > 0 else Decimal('0.00')

        context.update({
            'packages': context.get('maintenance_deals'),
            'clients': Client.objects.all().order_by('name'),
            'suppliers': Supplier.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_maint.count(),
            'total_packages_count': all_maint.count(),
            'active_count': all_maint.filter(status='ACTIVE').count(),
            'total_revenue': total_rev,
            'total_cost': total_cost,
            'total_profit': total_profit,
            'gross_margin': avg_margin,
            'avg_margin': avg_margin,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
        })
        return context


class SiteMaintenanceListView(LoginRequiredMixin, SiteMaintenanceContextMixin, ListView):
    model = BackToBackDeal
    template_name = 'finance/site_maintenance.html'
    context_object_name = 'maintenance_deals'
    paginate_by = 20

    def get_queryset(self):
        qs = BackToBackDeal.objects.filter(
            Q(deal_type='EQUIPMENT_SUBLEASE') | Q(deal_type='FREIGHT_SUBCONTRACT')
        ).select_related('client', 'supplier', 'project', 'site')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()

        if q:
            qs = qs.filter(
                Q(deal_number__icontains=q) |
                Q(title__icontains=q) |
                Q(client__name__icontains=q) |
                Q(supplier__name__icontains=q) |
                Q(site__name__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)
        if client_id:
            qs = qs.filter(client_id=client_id)

        return qs.order_by('-created_at')


class SiteMaintenanceCreateView(LoginRequiredMixin, SiteMaintenanceContextMixin, FinanceAuditFormMixin, CreateView):
    model = BackToBackDeal
    form_class = SiteMaintenanceForm
    template_name = 'finance/site_maintenance.html'
    entity_label = "Site Maintenance Package"

    def form_valid(self, form):
        if not form.instance.deal_type:
            form.instance.deal_type = 'EQUIPMENT_SUBLEASE'
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('finance:site_maintenance_list')


class SiteMaintenanceUpdateView(LoginRequiredMixin, SiteMaintenanceContextMixin, FinanceAuditFormMixin, UpdateView):
    model = BackToBackDeal
    form_class = SiteMaintenanceForm
    template_name = 'finance/site_maintenance.html'
    entity_label = "Site Maintenance Package"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            deal = self.get_object()
            return JsonResponse({
                'id': deal.pk,
                'deal_number': deal.deal_number,
                'title': deal.title,
                'client': deal.client_id,
                'supplier': deal.supplier_id,
                'project': deal.project_id,
                'site': deal.site_id,
                'deal_type': deal.deal_type,
                'client_revenue': str(deal.client_revenue),
                'supplier_cost': str(deal.supplier_cost),
                'currency': deal.currency,
                'exchange_rate': str(deal.exchange_rate),
                'status': deal.status,
                'notes': deal.notes,
                'gross_profit': str(deal.calculate_gross_profit()),
                'profit_margin': str(deal.calculate_profit_margin()),
            })
        return redirect('finance:site_maintenance_list')

    def get_success_url(self):
        return reverse('finance:site_maintenance_list')


class SiteMaintenanceDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        deal = get_object_or_404(BackToBackDeal, pk=pk)
        action = request.POST.get('action', 'cancel')

        if action == 'hard_delete':
            try:
                name = str(deal)
                deal.delete()
                messages.success(request, f"Site maintenance record '{name}' was permanently deleted.")
            except ProtectedError as e:
                deal.status = 'CANCELLED'
                deal.updated_by = request.user
                deal.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete maintenance record because it is referenced by {len(e.protected_objects)} "
                    f"associated record(s). Record status was set to Cancelled instead."
                )
        else:
            deal.status = 'CANCELLED'
            deal.updated_by = request.user
            deal.save()
            messages.success(request, f"Maintenance record '{deal.deal_number}' was cancelled.")

        return redirect('finance:site_maintenance_list')


# ==============================================================================
# Stream 6: Spare Parts Drop-Ship Supply Views
# ==============================================================================

class SparePartsContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'supplies' not in context:
            qs = PassThroughSupply.objects.select_related('supplier', 'client', 'project', 'site', 'inventory_item')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()
            supplier_id = self.request.GET.get('supplier', '').strip()

            if q:
                qs = qs.filter(
                    Q(transaction_number__icontains=q) |
                    Q(item_description__icontains=q) |
                    Q(supplier_po_reference__icontains=q) |
                    Q(client_delivery_ticket__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(supplier__name__icontains=q)
                )
            if status:
                qs = qs.filter(status=status)
            if client_id:
                qs = qs.filter(client_id=client_id)
            if supplier_id:
                qs = qs.filter(supplier_id=supplier_id)

            context['supplies'] = qs.order_by('-delivery_date', 'transaction_number')[:20]

        if 'form' not in context:
            context['form'] = PassThroughSupplyForm()

        all_pts = PassThroughSupply.objects.all()
        total_rev = all_pts.aggregate(total=Sum('client_total_price'))['total'] or Decimal('0.00')
        total_cost = all_pts.aggregate(total=Sum('supplier_total_cost'))['total'] or Decimal('0.00')
        total_profit = total_rev - total_cost
        avg_margin = ((total_profit / total_rev) * Decimal('100.00')).quantize(Decimal('0.01')) if total_rev > 0 else Decimal('0.00')

        context.update({
            'clients': Client.objects.all().order_by('name'),
            'suppliers': Supplier.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_pts.count(),
            'delivered_count': all_pts.filter(status='DELIVERED_TO_SITE').count(),
            'billed_count': all_pts.filter(status='BILLED_TO_CLIENT').count(),
            'total_revenue': total_rev,
            'total_client_billing': total_rev,
            'total_cost': total_cost,
            'total_supplier_cost': total_cost,
            'total_profit': total_profit,
            'avg_margin': avg_margin,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
            'selected_supplier': self.request.GET.get('supplier', '').strip(),
        })
        return context


class SparePartsDropShipListView(LoginRequiredMixin, SparePartsContextMixin, ListView):
    model = PassThroughSupply
    template_name = 'finance/spare_parts.html'
    context_object_name = 'supplies'
    paginate_by = 20

    def get_queryset(self):
        qs = PassThroughSupply.objects.select_related('supplier', 'client', 'project', 'site', 'inventory_item')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()
        supplier_id = self.request.GET.get('supplier', '').strip()

        if q:
            qs = qs.filter(
                Q(transaction_number__icontains=q) |
                Q(item_description__icontains=q) |
                Q(supplier_po_reference__icontains=q) |
                Q(client_delivery_ticket__icontains=q) |
                Q(client__name__icontains=q) |
                Q(supplier__name__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)
        if client_id:
            qs = qs.filter(client_id=client_id)
        if supplier_id:
            qs = qs.filter(supplier_id=supplier_id)

        return qs.order_by('-delivery_date', 'transaction_number')


class SparePartsDropShipCreateView(LoginRequiredMixin, SparePartsContextMixin, FinanceAuditFormMixin, CreateView):
    model = PassThroughSupply
    form_class = PassThroughSupplyForm
    template_name = 'finance/spare_parts.html'
    entity_label = "Drop-Ship Pass-Through Supply"

    def get_success_url(self):
        return reverse('finance:spare_parts_list')


class SparePartsDropShipUpdateView(LoginRequiredMixin, SparePartsContextMixin, FinanceAuditFormMixin, UpdateView):
    model = PassThroughSupply
    form_class = PassThroughSupplyForm
    template_name = 'finance/spare_parts.html'
    entity_label = "Drop-Ship Pass-Through Supply"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            pts = self.get_object()
            return JsonResponse({
                'id': pts.pk,
                'transaction_number': pts.transaction_number,
                'supplier': pts.supplier_id,
                'client': pts.client_id,
                'project': pts.project_id,
                'site': pts.site_id,
                'inventory_item': pts.inventory_item_id,
                'item_description': pts.item_description,
                'quantity': str(pts.quantity),
                'unit_of_measure': pts.unit_of_measure,
                'supplier_unit_cost': str(pts.supplier_unit_cost),
                'supplier_total_cost': str(pts.supplier_total_cost),
                'client_unit_price': str(pts.client_unit_price),
                'client_total_price': str(pts.client_total_price),
                'supplier_po_reference': pts.supplier_po_reference,
                'client_delivery_ticket': pts.client_delivery_ticket,
                'delivery_date': pts.delivery_date.isoformat() if pts.delivery_date else '',
                'status': pts.status,
                'notes': pts.notes,
                'gross_profit': str(pts.calculate_gross_profit()),
                'profit_margin': str(pts.calculate_profit_margin()),
            })
        return redirect('finance:spare_parts_list')

    def get_success_url(self):
        return reverse('finance:spare_parts_list')


class SparePartsDropShipDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        pts = get_object_or_404(PassThroughSupply, pk=pk)
        if pts.status == 'BILLED_TO_CLIENT':
            messages.error(
                request,
                f"Cannot delete drop-ship record '{pts.transaction_number}' because it has already been billed to the client."
            )
            return redirect('finance:spare_parts_list')

        action = request.POST.get('action', 'cancel')
        if action == 'hard_delete':
            try:
                name = str(pts)
                pts.delete()
                messages.success(request, f"Drop-ship supply '{name}' was permanently deleted.")
            except ProtectedError as e:
                pts.status = 'CANCELLED'
                pts.updated_by = request.user
                pts.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete drop-ship record because it is referenced by {len(e.protected_objects)} "
                    f"associated record(s). Status set to Cancelled instead."
                )
        else:
            pts.status = 'CANCELLED'
            pts.updated_by = request.user
            pts.save()
            messages.success(request, f"Drop-ship supply '{pts.transaction_number}' was cancelled.")

        return redirect('finance:spare_parts_list')


# Aliases for Stream 6
SparePartsListView = SparePartsDropShipListView
SparePartsCreateView = SparePartsDropShipCreateView
SparePartsUpdateView = SparePartsDropShipUpdateView
SparePartsDeleteView = SparePartsDropShipDeleteView


# ==============================================================================
# Stream 7: Client Invoicing & Receivables Views
# ==============================================================================

class ClientInvoiceContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'invoices' not in context:
            qs = ClientInvoice.objects.select_related('client', 'project', 'site').prefetch_related('line_items')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()
            currency = self.request.GET.get('currency', '').strip()

            if q:
                qs = qs.filter(
                    Q(invoice_number__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(notes__icontains=q)
                )
            if status:
                qs = qs.filter(status=status)
            if client_id:
                qs = qs.filter(client_id=client_id)
            if currency:
                qs = qs.filter(currency=currency)

            context['invoices'] = qs.order_by('-issue_date', '-created_at')[:20]

        if 'form' not in context:
            context['form'] = ClientInvoiceForm()

        all_inv = ClientInvoice.objects.all()
        today = timezone.now().date()
        total_usd = all_inv.filter(currency='USD').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        total_egp = all_inv.filter(currency='EGP').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        overdue_cnt = all_inv.filter(due_date__lt=today).exclude(status__in=['PAID', 'CANCELLED']).count()

        context.update({
            'clients': Client.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'sites': Site.objects.all().order_by('name'),
            'total_count': all_inv.count(),
            'draft_count': all_inv.filter(status='DRAFT').count(),
            'submitted_count': all_inv.filter(status='SUBMITTED').count(),
            'approved_count': all_inv.filter(status='APPROVED').count(),
            'paid_count': all_inv.filter(status='PAID').count(),
            'total_invoiced_usd': total_usd,
            'total_invoiced_egp': total_egp,
            'total_paid_usd': all_inv.filter(currency='USD', status='PAID').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00'),
            'overdue_count': overdue_cnt,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_client': self.request.GET.get('client', '').strip(),
            'selected_currency': self.request.GET.get('currency', '').strip(),
        })
        return context


class ClientInvoiceListView(LoginRequiredMixin, ClientInvoiceContextMixin, ListView):
    model = ClientInvoice
    template_name = 'finance/client_invoices.html'
    context_object_name = 'invoices'
    paginate_by = 20

    def get_queryset(self):
        qs = ClientInvoice.objects.select_related('client', 'project', 'site').prefetch_related('line_items')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()
        currency = self.request.GET.get('currency', '').strip()

        if q:
            qs = qs.filter(
                Q(invoice_number__icontains=q) |
                Q(client__name__icontains=q) |
                Q(notes__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)
        if client_id:
            qs = qs.filter(client_id=client_id)
        if currency:
            qs = qs.filter(currency=currency)

        return qs.order_by('-issue_date', '-created_at')


class ClientInvoiceCreateView(LoginRequiredMixin, ClientInvoiceContextMixin, FinanceAuditFormMixin, CreateView):
    model = ClientInvoice
    form_class = ClientInvoiceForm
    template_name = 'finance/client_invoices.html'
    entity_label = "Client Invoice"

    def get_success_url(self):
        return reverse('finance:client_invoices_list')


class ClientInvoiceUpdateView(LoginRequiredMixin, ClientInvoiceContextMixin, FinanceAuditFormMixin, UpdateView):
    model = ClientInvoice
    form_class = ClientInvoiceForm
    template_name = 'finance/client_invoices.html'
    entity_label = "Client Invoice"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            inv = self.get_object()
            return JsonResponse({
                'id': inv.pk,
                'invoice_number': inv.invoice_number,
                'client': inv.client_id,
                'project': inv.project_id,
                'site': inv.site_id,
                'issue_date': inv.issue_date.isoformat() if inv.issue_date else '',
                'due_date': inv.due_date.isoformat() if inv.due_date else '',
                'currency': inv.currency,
                'exchange_rate': str(inv.exchange_rate),
                'subtotal': str(inv.subtotal),
                'tax_rate_percent': str(inv.tax_rate_percent),
                'tax_amount': str(inv.tax_amount),
                'discount_amount': str(inv.discount_amount),
                'total_amount': str(inv.total_amount),
                'status': inv.status,
                'notes': inv.notes,
            })
        return redirect('finance:client_invoices_list')

    def get_success_url(self):
        return reverse('finance:client_invoices_list')


class ClientInvoiceDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        inv = get_object_or_404(ClientInvoice, pk=pk)
        if inv.status in ['APPROVED', 'PAID']:
            messages.error(
                request,
                f"Cannot delete invoice '{inv.invoice_number}' because it is already {inv.get_status_display()}."
            )
            return redirect('finance:client_invoices_list')

        action = request.POST.get('action', 'cancel')
        if action == 'hard_delete':
            try:
                name = str(inv)
                inv.delete()
                messages.success(request, f"Client invoice '{name}' was permanently deleted.")
            except ProtectedError as e:
                inv.status = 'CANCELLED'
                inv.updated_by = request.user
                inv.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete invoice because it is referenced by {len(e.protected_objects)} "
                    f"associated record(s). Status set to Cancelled instead."
                )
        else:
            inv.status = 'CANCELLED'
            inv.updated_by = request.user
            inv.save()
            messages.success(request, f"Client invoice '{inv.invoice_number}' was cancelled.")

        return redirect('finance:client_invoices_list')


class ClientInvoiceItemCreateView(LoginRequiredMixin, View):
    def post(self, request, invoice_pk):
        invoice = get_object_or_404(ClientInvoice, pk=invoice_pk)
        if invoice.status in ['APPROVED', 'PAID']:
            messages.error(request, f"Cannot add line items to an invoice that is already {invoice.get_status_display()}.")
            return redirect('finance:client_invoices_list')

        form = InvoiceLineItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.invoice = invoice
            item.save()
            invoice.recalculate_totals()
            messages.success(request, f"Line item '{item.description}' added to invoice '{invoice.invoice_number}'.")
        else:
            for field, errors in form.errors.items():
                messages.error(request, f"{field.title()}: {', '.join(errors)}")
        return redirect('finance:client_invoices_list')


class ClientInvoiceItemDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        item = get_object_or_404(InvoiceLineItem, pk=pk)
        invoice = item.invoice
        if invoice.status in ['APPROVED', 'PAID']:
            messages.error(request, f"Cannot remove items from an invoice that is already {invoice.get_status_display()}.")
            return redirect('finance:client_invoices_list')

        desc = item.description
        item.delete()
        invoice.recalculate_totals()
        messages.success(request, f"Line item '{desc}' was removed from invoice '{invoice.invoice_number}'.")
        return redirect('finance:client_invoices_list')


class ClientInvoicePrintView(LoginRequiredMixin, DetailView):
    """
    Renders an official high-fidelity, printable commercial tax invoice.
    Designed for print dialog (Ctrl+P / ⌘P) and PDF export with bilingual company letterhead,
    client billing profile, line items, Free Zone tax status, and bank wire details.
    """
    model = ClientInvoice
    template_name = 'finance/invoice_print.html'
    context_object_name = 'invoice'

    def get_queryset(self):
        return super().get_queryset().select_related(
            'client', 'project', 'site'
        ).prefetch_related('line_items')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        invoice = self.object
        context.update({
            'line_items': invoice.line_items.all().order_by('id'),
            'total_items_count': invoice.line_items.count(),
            'company_name_en': 'AL NADA OIL SERVICES FREE ZONE',
            'company_name_ar': 'شركة الندا لخدمات البترول - منطقة حرة',
            'tax_exemption_ref': 'Egyptian Investment Law No. 72 of 2017 - Public Free Zone Exemption',
        })
        return context


# ==============================================================================
# Stream 8: Supplier Payables (Vendor Bills) Views
# ==============================================================================

class SupplierBillContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'bills' not in context:
            qs = SupplierBill.objects.select_related('supplier', 'project').prefetch_related('line_items')
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            supplier_id = self.request.GET.get('supplier', '').strip()
            currency = self.request.GET.get('currency', '').strip()

            if q:
                qs = qs.filter(
                    Q(bill_number__icontains=q) |
                    Q(supplier__name__icontains=q) |
                    Q(reference_po__icontains=q) |
                    Q(notes__icontains=q)
                )
            if status:
                qs = qs.filter(status=status)
            if supplier_id:
                qs = qs.filter(supplier_id=supplier_id)
            if currency:
                qs = qs.filter(currency=currency)

            context['bills'] = qs.order_by('-bill_date', '-created_at')[:20]

        if 'form' not in context:
            context['form'] = SupplierBillForm()

        all_bills = SupplierBill.objects.all()
        today = timezone.now().date()
        total_usd = all_bills.filter(currency='USD').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        total_egp = all_bills.filter(currency='EGP').aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        overdue_cnt = all_bills.filter(due_date__lt=today).exclude(status__in=['PAID', 'CANCELLED']).count()

        context.update({
            'suppliers': Supplier.objects.all().order_by('name'),
            'projects': Project.objects.all().order_by('name'),
            'total_count': all_bills.count(),
            'draft_count': all_bills.filter(status='DRAFT').count(),
            'approved_count': all_bills.filter(status='APPROVED').count(),
            'pending_bills_count': all_bills.filter(status__in=['DRAFT', 'APPROVED']).count(),
            'paid_count': all_bills.filter(status='PAID').count(),
            'total_bills_usd': total_usd,
            'total_payables_usd': total_usd,
            'total_bills_egp': total_egp,
            'overdue_count': overdue_cnt,
            'search_query': self.request.GET.get('q', '').strip(),
            'status_filter': self.request.GET.get('status', '').strip(),
            'selected_supplier': self.request.GET.get('supplier', '').strip(),
            'selected_currency': self.request.GET.get('currency', '').strip(),
        })
        return context


class SupplierBillListView(LoginRequiredMixin, SupplierBillContextMixin, ListView):
    model = SupplierBill
    template_name = 'finance/supplier_payables.html'
    context_object_name = 'bills'
    paginate_by = 20

    def get_queryset(self):
        qs = SupplierBill.objects.select_related('supplier', 'project').prefetch_related('line_items')
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        supplier_id = self.request.GET.get('supplier', '').strip()
        currency = self.request.GET.get('currency', '').strip()

        if q:
            qs = qs.filter(
                Q(bill_number__icontains=q) |
                Q(supplier__name__icontains=q) |
                Q(reference_po__icontains=q) |
                Q(notes__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)
        if supplier_id:
            qs = qs.filter(supplier_id=supplier_id)
        if currency:
            qs = qs.filter(currency=currency)

        return qs.order_by('-bill_date', '-created_at')


class SupplierBillCreateView(LoginRequiredMixin, SupplierBillContextMixin, FinanceAuditFormMixin, CreateView):
    model = SupplierBill
    form_class = SupplierBillForm
    template_name = 'finance/supplier_payables.html'
    entity_label = "Supplier Bill"

    def get_success_url(self):
        return reverse('finance:supplier_payables_list')


class SupplierBillUpdateView(LoginRequiredMixin, SupplierBillContextMixin, FinanceAuditFormMixin, UpdateView):
    model = SupplierBill
    form_class = SupplierBillForm
    template_name = 'finance/supplier_payables.html'
    entity_label = "Supplier Bill"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            bill = self.get_object()
            return JsonResponse({
                'id': bill.pk,
                'bill_number': bill.bill_number,
                'supplier': bill.supplier_id,
                'project': bill.project_id,
                'reference_po': bill.reference_po,
                'bill_date': bill.bill_date.isoformat() if bill.bill_date else '',
                'due_date': bill.due_date.isoformat() if bill.due_date else '',
                'currency': bill.currency,
                'exchange_rate': str(bill.exchange_rate),
                'subtotal': str(bill.subtotal),
                'tax_amount': str(bill.tax_amount),
                'total_amount': str(bill.total_amount),
                'status': bill.status,
                'notes': bill.notes,
            })
        return redirect('finance:supplier_payables_list')

    def get_success_url(self):
        return reverse('finance:supplier_payables_list')


class SupplierBillDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        bill = get_object_or_404(SupplierBill, pk=pk)
        if bill.status == 'PAID':
            messages.error(
                request,
                f"Cannot delete bill '{bill.bill_number}' because it is marked as Paid."
            )
            return redirect('finance:supplier_payables_list')

        action = request.POST.get('action', 'cancel')
        if action == 'hard_delete':
            try:
                name = str(bill)
                bill.delete()
                messages.success(request, f"Supplier bill '{name}' was permanently deleted.")
            except ProtectedError as e:
                bill.status = 'CANCELLED'
                bill.updated_by = request.user
                bill.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete bill because it is referenced by {len(e.protected_objects)} "
                    f"associated record(s). Status set to Cancelled instead."
                )
        else:
            bill.status = 'CANCELLED'
            bill.updated_by = request.user
            bill.save()
            messages.success(request, f"Supplier bill '{bill.bill_number}' was cancelled.")

        return redirect('finance:supplier_payables_list')


class SupplierBillItemCreateView(LoginRequiredMixin, View):
    def post(self, request, bill_pk):
        bill = get_object_or_404(SupplierBill, pk=bill_pk)
        if bill.status == 'PAID':
            messages.error(request, "Cannot add items to a bill that has already been paid.")
            return redirect('finance:supplier_payables_list')

        form = SupplierBillLineItemForm(request.POST)
        if form.is_valid():
            item = form.save(commit=False)
            item.bill = bill
            item.save()
            bill.recalculate_totals()
            messages.success(request, f"Line item '{item.description}' added to bill '{bill.bill_number}'.")
        else:
            for field, errors in form.errors.items():
                messages.error(request, f"{field.title()}: {', '.join(errors)}")
        return redirect('finance:supplier_payables_list')


class SupplierBillItemDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        item = get_object_or_404(SupplierBillLineItem, pk=pk)
        bill = item.bill
        if bill.status == 'PAID':
            messages.error(request, "Cannot remove items from a bill that has already been paid.")
            return redirect('finance:supplier_payables_list')

        desc = item.description
        item.delete()
        bill.recalculate_totals()
        messages.success(request, f"Line item '{desc}' was removed from bill '{bill.bill_number}'.")
        return redirect('finance:supplier_payables_list')


# Aliases for Stream 8
SupplierPayablesListView = SupplierBillListView
SupplierPayablesCreateView = SupplierBillCreateView
SupplierPayablesUpdateView = SupplierBillUpdateView
SupplierPayablesDeleteView = SupplierBillDeleteView

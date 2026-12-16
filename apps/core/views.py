from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import TemplateView
from django.db.models import Sum, Q, F

from apps.core.models import Branch


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = 'dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        User = get_user_model()

        # Organization & User Context (honor session active branch)
        branches = Branch.objects.filter(is_active=True)
        context['branches'] = branches
        active_branch_id = self.request.session.get('active_branch_id')
        active_branch = None
        if active_branch_id:
            try:
                active_branch = branches.filter(id=int(active_branch_id)).first()
            except (ValueError, TypeError):
                active_branch = None
        if not active_branch and getattr(user, 'branch', None) and user.branch and user.branch.is_active:
            active_branch = user.branch
        if not active_branch:
            active_branch = branches.first()
        context['active_branch'] = active_branch

        # Base Platform Metrics
        context['total_branches_count'] = Branch.objects.count()
        context['active_branches_count'] = branches.count()
        context['total_users_count'] = User.objects.count()
        context['active_users_count'] = User.objects.filter(is_active=True).count()
        context['admin_users_count'] = User.objects.filter(is_superuser=True).count()
        context['staff_users_count'] = User.objects.filter(is_staff=True).count()

        # Phase 1: Drilling Rentals Operational Metrics
        from apps.drilling_rentals.models import DrillingTool, RentalContract, MobilizationTicket
        from apps.logistics_freight.models import FreeZoneShipment, DispatchManifest

        active_contracts = RentalContract.objects.filter(status=RentalContract.ContractStatus.ACTIVE)
        context['active_contracts_count'] = active_contracts.count()
        context['total_day_rate_active'] = active_contracts.aggregate(total=Sum('day_rate_usd'))['total'] or 0
        all_tools = DrillingTool.objects.all()
        context['total_tools_count'] = all_tools.count()
        context['tools_on_rent_count'] = all_tools.filter(status=DrillingTool.ToolStatus.ON_RENT).count()
        context['tools_available_count'] = all_tools.filter(status=DrillingTool.ToolStatus.AVAILABLE).count()

        # Scoped tools strictly for the active yard
        if active_branch:
            from apps.drilling_rentals.views import DrillingToolListView
            yard_filter = DrillingToolListView.get_branch_filter(active_branch)
            context['yard_tools_count'] = all_tools.filter(yard_filter).distinct().count()
            context['yard_available_tools_count'] = all_tools.filter(yard_filter, status=DrillingTool.ToolStatus.AVAILABLE).distinct().count()
        else:
            context['yard_tools_count'] = context['total_tools_count']
            context['yard_available_tools_count'] = context['tools_available_count']

        # Phase 1: Logistics & Free Zone Metrics
        context['active_shipments_count'] = FreeZoneShipment.objects.exclude(status=FreeZoneShipment.ShipmentStatus.CLOSED).count()
        context['dispatched_manifests_count'] = DispatchManifest.objects.filter(status=DispatchManifest.ManifestStatus.DISPATCHED).count()
        context['total_manifests_count'] = DispatchManifest.objects.count()

        # Phase 2: General Store & Inventory Catalog Metrics (strictly scoped to active branch)
        try:
            from apps.inventory_supplies.models import InventoryItem, WarehouseStock, StockMovement
            items_qs = InventoryItem.objects.filter(is_active=True)
            context['inventory_items_count'] = items_qs.count()

            if active_branch:
                branch_stocks = WarehouseStock.objects.filter(branch=active_branch)
                context['active_branch_stocks_count'] = branch_stocks.filter(quantity_on_hand__gt=0).count()
                context['active_branch_stock_units'] = branch_stocks.aggregate(total=Sum('quantity_on_hand'))['total'] or 0
                context['active_branch_low_stock_count'] = branch_stocks.filter(
                    quantity_on_hand__lte=F('inventory_item__minimum_reorder_level')
                ).count()
                context['recent_movements'] = StockMovement.objects.filter(
                    Q(source_branch=active_branch) | Q(destination_branch=active_branch)
                ).select_related('inventory_item', 'source_branch', 'destination_branch', 'created_by').order_by('-movement_date', '-created_at')[:6]

                # Scoped inventory items: prioritize items stationed at this active yard first
                yard_stocks = list(
                    WarehouseStock.objects.filter(branch=active_branch, quantity_on_hand__gt=0)
                    .select_related('inventory_item', 'inventory_item__category')
                    .order_by('-quantity_on_hand')[:8]
                )
                preview_items = []
                seen_ids = set()
                for ws in yard_stocks:
                    itm = ws.inventory_item
                    itm.yard_qty = ws.quantity_on_hand
                    itm.yard_bin = ws.bin_location
                    itm.yard_is_low = ws.is_low_stock
                    itm.yard_stocked = True
                    preview_items.append(itm)
                    seen_ids.add(itm.id)

                # Pad with other catalog items if fewer than 8 so table is informative
                if len(preview_items) < 8:
                    other_items = list(
                        items_qs.exclude(id__in=seen_ids)
                        .select_related('category')
                        .prefetch_related('warehouse_stocks')[:8 - len(preview_items)]
                    )
                    for itm in other_items:
                        ws = itm.get_stock_at_branch(active_branch)
                        itm.yard_qty = ws.quantity_on_hand if ws else 0
                        itm.yard_bin = ws.bin_location if ws else ''
                        itm.yard_is_low = itm.yard_qty <= itm.minimum_reorder_level
                        itm.yard_stocked = (ws is not None and ws.quantity_on_hand > 0)
                        preview_items.append(itm)

                context['recent_inventory_items'] = preview_items
            else:
                context['active_branch_stocks_count'] = WarehouseStock.objects.count()
                context['active_branch_stock_units'] = WarehouseStock.objects.aggregate(total=Sum('quantity_on_hand'))['total'] or 0
                context['active_branch_low_stock_count'] = 0
                context['recent_movements'] = StockMovement.objects.select_related(
                    'inventory_item', 'source_branch', 'destination_branch', 'created_by'
                ).order_by('-movement_date', '-created_at')[:6]
                preview_items = list(items_qs.select_related('category')[:8])
                for itm in preview_items:
                    itm.yard_qty = itm.total_stock
                    itm.yard_bin = ''
                    itm.yard_is_low = itm.is_low_stock
                    itm.yard_stocked = True
                context['recent_inventory_items'] = preview_items
        except Exception:
            context['inventory_items_count'] = 0
            context['active_branch_stocks_count'] = 0
            context['active_branch_stock_units'] = 0
            context['active_branch_low_stock_count'] = 0
            context['recent_inventory_items'] = []
            context['recent_movements'] = []

        # Phase 1: Operational Records (scoped where applicable)
        active_rentals = RentalContract.objects.filter(status=RentalContract.ContractStatus.ACTIVE).order_by('-start_date')[:5]
        context['recent_rentals'] = active_rentals if active_rentals.exists() else RentalContract.objects.order_by('-start_date')[:5]
        context['recent_manifests'] = DispatchManifest.objects.order_by('-created_at')[:5]
        context['recent_shipments'] = FreeZoneShipment.objects.order_by('-created_at')[:5]

        # Recent yard mobilization dispatches
        if active_branch:
            context['recent_mob_tickets'] = MobilizationTicket.objects.filter(
                Q(origin__icontains=active_branch.name) | Q(origin__icontains=active_branch.code) |
                (Q(origin__icontains='Free Zone') if 'free zone' in active_branch.name.lower() else Q(origin__icontains='HQ'))
            ).select_related('contract').order_by('-dispatch_date')[:5]
        else:
            context['recent_mob_tickets'] = MobilizationTicket.objects.select_related('contract').order_by('-dispatch_date')[:5]

        # Recent Activity / Records
        context['recent_users'] = User.objects.select_related('branch').order_by('-date_joined')[:5]
        context['recent_branches'] = Branch.objects.order_by('-created_at')[:5]

        return context


@login_required
def htmx_stats_partial(request):
    """
    HTMX partial endpoint to dynamically refresh the base system status & metrics cards.
    """
    view = DashboardView()
    view.setup(request)
    context = view.get_context_data()
    return render(request, 'partials/kpi_cards.html', context)


@login_required
def switch_branch(request, pk):
    """
    Switches the active operational branch in the session and user model,
    then redirects back safely to the referring view, updating or clearing any
    stale branch query parameter to prevent sticking on the previous branch.
    """
    branch = get_object_or_404(Branch, pk=pk, is_active=True)
    request.session['active_branch_id'] = branch.pk
    request.session.modified = True

    if hasattr(request.user, 'branch'):
        request.user.branch = branch
        request.user.save(update_fields=['branch'])

    referer = request.META.get('HTTP_REFERER')
    if referer and 'switch-branch' not in referer and url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}):
        from urllib.parse import urlparse, parse_qs, urlencode, urlunparse
        try:
            parsed = urlparse(referer)
            query = parse_qs(parsed.query)
            if 'branch' in query:
                query['branch'] = [str(branch.pk)]
                new_query = urlencode(query, doseq=True)
                cleaned_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment))
                return redirect(cleaned_url)
        except Exception:
            pass
        return redirect(referer)
    return redirect('core:dashboard')



@login_required
def universal_search(request):
    """
    Live Cmd + K Universal Search endpoint returning HTMX partial or JSON results across:
    - Drilling Tools (DrillingTool)
    - Rental Contracts (RentalContract)
    - Store Inventory Items (InventoryItem)
    - Free Zone Shipments (FreeZoneShipment)
    - Field Dispatch Manifests (DispatchManifest)
    """
    q = request.GET.get('q', '').strip()
    results = []

    if len(q) >= 2:
        from apps.drilling_rentals.models import DrillingTool, RentalContract
        from apps.logistics_freight.models import FreeZoneShipment, DispatchManifest
        from apps.inventory_supplies.models import InventoryItem

        q_norm = q.replace(' ', '_')

        # 1. Drilling Tools
        tools = DrillingTool.objects.filter(
            Q(serial_number__icontains=q) |
            Q(tool_type__icontains=q) |
            Q(tool_type__icontains=q_norm) |
            Q(api_connection__icontains=q) |
            Q(description__icontains=q)
        )[:5]
        for tool in tools:
            results.append({
                'category': 'Drilling Tool',
                'badge_color': 'bg-oil-50 text-oil-700 border-oil-200',
                'icon': 'wrench',
                'title': f"{tool.serial_number} — {tool.get_tool_type_display()}",
                'subtitle': f"{tool.api_connection} • {tool.grade} • Loc: {tool.current_location}",
                'url': f"{reverse('drilling_rentals:tool_list')}?search={tool.serial_number}",
            })

        # 2. Rental Contracts
        contracts = RentalContract.objects.filter(
            Q(contract_number__icontains=q) |
            Q(client_name__icontains=q) |
            Q(rig_name__icontains=q) |
            Q(well_name__icontains=q)
        )[:5]
        for c in contracts:
            results.append({
                'category': 'Rental Contract',
                'badge_color': 'bg-rose-50 text-oilred-700 border-rose-200',
                'icon': 'file-text',
                'title': f"{c.contract_number} — {c.client_name}",
                'subtitle': f"Rig: {c.rig_name} • ${c.day_rate_usd:,.0f}/d • {c.get_status_display()}",
                'url': reverse('drilling_rentals:contract_detail', kwargs={'pk': c.pk}),
            })

        # 3. Store Inventory Items
        items = InventoryItem.objects.filter(
            Q(item_code__icontains=q) |
            Q(name__icontains=q) |
            Q(part_number__icontains=q) |
            Q(manufacturer__icontains=q) |
            Q(category__name__icontains=q) |
            Q(description__icontains=q)
        )[:5]
        for item in items:
            results.append({
                'category': 'Store Inventory',
                'badge_color': 'bg-emerald-50 text-emerald-700 border-emerald-200',
                'icon': 'boxes',
                'title': f"{item.item_code} — {item.name}",
                'subtitle': f"Part: {item.part_number or 'N/A'} • {item.category.name} • {item.get_unit_of_measure_display()}",
                'url': reverse('inventory_supplies:item_detail', kwargs={'pk': item.pk}),
            })

        # 4. Free Zone Shipments
        shipments = FreeZoneShipment.objects.filter(
            Q(customs_declaration_number__icontains=q) |
            Q(bill_of_lading__icontains=q) |
            Q(container_number__icontains=q) |
            Q(shipper__icontains=q) |
            Q(goods_description__icontains=q)
        )[:5]
        for s in shipments:
            results.append({
                'category': 'FZ Shipment',
                'badge_color': 'bg-blue-50 text-blue-700 border-blue-200',
                'icon': 'anchor',
                'title': f"Dec #{s.customs_declaration_number} — B/L {s.bill_of_lading}",
                'subtitle': f"{s.get_port_of_entry_display()} • {s.shipper} • {s.get_status_display()}",
                'url': f"{reverse('logistics_freight:shipment_list')}?search={s.bill_of_lading}",
            })


        # 5. Dispatch Manifests
        manifests = DispatchManifest.objects.filter(
            Q(manifest_number__icontains=q) |
            Q(transit_permit_number__icontains=q) |
            Q(driver_name__icontains=q) |
            Q(vehicle_plate__icontains=q) |
            Q(destination_field__icontains=q)
        )[:5]
        for m in manifests:
            results.append({
                'category': 'Field Dispatch',
                'badge_color': 'bg-amber-50 text-amber-800 border-amber-200',
                'icon': 'truck',
                'title': f"{m.manifest_number} → {m.destination_field}",
                'subtitle': f"Permit: {m.transit_permit_number} • Driver: {m.driver_name} • {m.get_status_display()}",
                'url': reverse('logistics_freight:manifest_detail', kwargs={'pk': m.pk}),
            })

    # Support JSON format
    is_json = request.GET.get('format') == 'json' or 'application/json' in request.headers.get('Accept', '')
    if is_json:
        return JsonResponse({
            'query': q,
            'total_count': len(results),
            'results': results,
        })

    # Support HTMX partial rendering
    return render(request, 'partials/search_results.html', {
        'query': q,
        'results': results,
    })


class OperationsDataEntryView(LoginRequiredMixin, TemplateView):
    """
    Central Operations Master Data & Quick Data Entry Hub.
    Allows managing Contracts, Suppliers, Drivers, Vehicles/Fleet, Clients, and Sites.
    """
    template_name = 'core/operations_data_entry.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from apps.finance.models import Client, Supplier, Site, Project, ContractSchedule
        from apps.drilling_rentals.models import RentalContract
        from apps.logistics_freight.models import Driver, Vehicle

        search = self.request.GET.get('q', '').strip()
        active_tab = self.request.GET.get('tab', 'contracts').lower()
        context['active_tab'] = active_tab
        context['search_query'] = search

        # Querysets with optional search
        contracts_qs = ContractSchedule.objects.select_related('client').all()
        suppliers_qs = Supplier.objects.all()
        drivers_qs = Driver.objects.all()
        vehicles_qs = Vehicle.objects.select_related('assigned_driver').all()
        clients_qs = Client.objects.all()
        sites_qs = Site.objects.select_related('client', 'project').all()
        projects_qs = Project.objects.select_related('client', 'branch').all()

        if search:
            contracts_qs = contracts_qs.filter(Q(schedule_number__icontains=search) | Q(title__icontains=search) | Q(client__name__icontains=search))
            suppliers_qs = suppliers_qs.filter(Q(name__icontains=search) | Q(code__icontains=search) | Q(contact_person__icontains=search) | Q(phone__icontains=search))
            drivers_qs = drivers_qs.filter(Q(name__icontains=search) | Q(phone__icontains=search) | Q(license_number__icontains=search) | Q(national_id__icontains=search))
            vehicles_qs = vehicles_qs.filter(Q(plate_number__icontains=search) | Q(carrier_company__icontains=search) | Q(capacity__icontains=search))
            clients_qs = clients_qs.filter(Q(name__icontains=search) | Q(code__icontains=search) | Q(contact_person__icontains=search))
            sites_qs = sites_qs.filter(Q(name__icontains=search) | Q(code__icontains=search) | Q(region__icontains=search))
            projects_qs = projects_qs.filter(Q(code__icontains=search) | Q(name__icontains=search) | Q(client__name__icontains=search))

        context['contracts'] = contracts_qs[:50]
        context['suppliers'] = suppliers_qs[:50]
        context['drivers'] = drivers_qs[:50]
        context['vehicles'] = vehicles_qs[:50]
        context['clients'] = clients_qs[:50]
        context['sites'] = sites_qs[:50]
        context['projects'] = projects_qs[:50]

        # Counts
        context['contracts_count'] = ContractSchedule.objects.count()
        context['suppliers_count'] = Supplier.objects.count()
        context['drivers_count'] = Driver.objects.count()
        context['vehicles_count'] = Vehicle.objects.count()
        context['clients_count'] = Client.objects.count()
        context['sites_count'] = Site.objects.count()
        context['projects_count'] = Project.objects.count()

        return context


# ==============================================================================
# Operations & Master Data Dedicated Frontend CRUD Views
# ==============================================================================

from decimal import Decimal
from django.contrib import messages
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import ProtectedError, Sum, Count, Q
from django.views import View
from django.views.generic import ListView, CreateView, UpdateView

from apps.finance.models import (
    Client,
    ContractSchedule,
    ContractScheduleItem,
    Project,
    Site,
    Supplier,
)
from apps.logistics_freight.models import Driver, Vehicle
from .forms import (
    ClientForm,
    ContractScheduleForm,
    ContractScheduleItemForm,
    DriverForm,
    ProjectForm,
    SiteForm,
    SupplierForm,
    VehicleForm,
)


class OperationsAuditFormMixin:
    """
    Mixin for Operations CRUD forms:
    - Auto-assigns created_by on creation (if AuditModel)
    - Auto-assigns updated_by on create/update (if AuditModel)
    - Dispatches flash toast messages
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


# ------------------------------------------------------------------------------
# 1. Contracts & Rate Schedules Views
# ------------------------------------------------------------------------------

class ContractScheduleContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'contracts' not in context:
            qs = ContractSchedule.objects.select_related('client', 'project').prefetch_related('line_items').all()
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()
            if q:
                qs = qs.filter(
                    Q(schedule_number__icontains=q) |
                    Q(contract_reference__icontains=q) |
                    Q(title__icontains=q) |
                    Q(client__name__icontains=q)
                )
            if status == 'active':
                qs = qs.filter(is_active=True)
            elif status == 'inactive':
                qs = qs.filter(is_active=False)
            if client_id:
                qs = qs.filter(client_id=client_id)
            context['contracts'] = qs.order_by('-start_date', 'schedule_number')[:20]
        if 'form' not in context:
            context['form'] = ContractScheduleForm()
        if 'item_form' not in context:
            context['item_form'] = ContractScheduleItemForm()
        context['clients'] = Client.objects.all().order_by('name')
        context['total_count'] = ContractSchedule.objects.count()
        context['active_count'] = ContractSchedule.objects.filter(is_active=True).count()
        context['clients_count'] = Client.objects.filter(contract_schedules__isnull=False).distinct().count()
        context['total_ceiling_usd'] = ContractSchedule.objects.filter(is_active=True).aggregate(
            total=Sum('ceiling_budget_usd')
        )['total'] or Decimal('0.00')
        context['total_items_count'] = ContractScheduleItem.objects.count()
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['status_filter'] = self.request.GET.get('status', '').strip()
        context['selected_status'] = self.request.GET.get('status', '').strip()
        context['selected_client'] = self.request.GET.get('client', '').strip()
        return context


class ContractScheduleListView(LoginRequiredMixin, ContractScheduleContextMixin, ListView):
    model = ContractSchedule
    template_name = 'core/operations_contracts.html'
    context_object_name = 'contracts'
    paginate_by = 20

    def get_queryset(self):
        qs = ContractSchedule.objects.select_related('client', 'project').prefetch_related('line_items').all()
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()

        if q:
            qs = qs.filter(
                Q(schedule_number__icontains=q) |
                Q(contract_reference__icontains=q) |
                Q(title__icontains=q) |
                Q(client__name__icontains=q)
            )
        if status == 'active':
            qs = qs.filter(is_active=True)
        elif status == 'inactive':
            qs = qs.filter(is_active=False)
        if client_id:
            qs = qs.filter(client_id=client_id)

        return qs.order_by('-start_date', 'schedule_number')


class ContractScheduleCreateView(LoginRequiredMixin, ContractScheduleContextMixin, OperationsAuditFormMixin, CreateView):
    model = ContractSchedule
    form_class = ContractScheduleForm
    template_name = 'core/operations_contracts.html'
    entity_label = "Contract Schedule"

    def get_success_url(self):
        return reverse('core:operations_contracts')


class ContractScheduleUpdateView(LoginRequiredMixin, ContractScheduleContextMixin, OperationsAuditFormMixin, UpdateView):
    model = ContractSchedule
    form_class = ContractScheduleForm
    template_name = 'core/operations_contracts.html'
    entity_label = "Contract Schedule"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            obj = self.get_object()
            return JsonResponse({
                'id': obj.pk,
                'schedule_number': obj.schedule_number,
                'contract_reference': obj.contract_reference,
                'client': obj.client_id,
                'project': obj.project_id,
                'title': obj.title,
                'start_date': obj.start_date.isoformat() if obj.start_date else '',
                'end_date': obj.end_date.isoformat() if obj.end_date else '',
                'ceiling_budget_usd': str(obj.ceiling_budget_usd) if obj.ceiling_budget_usd is not None else '',
                'is_active': obj.is_active,
            })
        return redirect('core:operations_contracts')

    def get_success_url(self):
        return reverse('core:operations_contracts')


class ContractScheduleDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        schedule = get_object_or_404(ContractSchedule, pk=pk)
        action = request.POST.get('action', 'deactivate')

        if action == 'hard_delete':
            try:
                name = str(schedule)
                schedule.delete()
                messages.success(request, f"Contract schedule '{name}' was permanently deleted.")
            except ProtectedError as e:
                schedule.is_active = False
                schedule.updated_by = request.user
                schedule.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete '{schedule}' because it has {len(e.protected_objects)} "
                    f"associated record(s). It has been deactivated instead."
                )
        else:
            schedule.is_active = False
            schedule.updated_by = request.user
            schedule.save()
            messages.success(request, f"Contract schedule '{schedule.schedule_number}' was deactivated.")

        return redirect('core:operations_contracts')


class ContractScheduleItemCreateView(LoginRequiredMixin, ContractScheduleContextMixin, CreateView):
    model = ContractScheduleItem
    form_class = ContractScheduleItemForm
    template_name = 'core/operations_contracts.html'

    def get_schedule(self):
        schedule_id = self.kwargs.get('contract_pk') or self.kwargs.get('schedule_id')
        return get_object_or_404(ContractSchedule, pk=schedule_id)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        schedule = self.get_schedule()
        kwargs['schedule'] = schedule
        if 'instance' not in kwargs or kwargs['instance'] is None:
            kwargs['instance'] = ContractScheduleItem(schedule=schedule)
        else:
            kwargs['instance'].schedule = schedule
        return kwargs

    def form_valid(self, form):
        schedule = self.get_schedule()
        item = form.save(commit=False)
        item.schedule = schedule
        try:
            item.save()
        except IntegrityError:
            form.add_error('item_code', f"Item code '{item.item_code}' is already registered for this schedule.")
            return self.form_invalid(form)

        messages.success(self.request, f"Scope item '{item.item_code}' added to contract {schedule.schedule_number}.")
        is_json = (
            self.request.headers.get('x-requested-with') == 'XMLHttpRequest' or
            'application/json' in self.request.headers.get('Accept', '')
        )
        if is_json:
            return JsonResponse({'status': 'ok', 'id': item.pk, 'item_code': item.item_code})
        return redirect('core:operations_contracts')

    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for err in errors:
                messages.error(self.request, err)
        is_json = (
            self.request.headers.get('x-requested-with') == 'XMLHttpRequest' or
            'application/json' in self.request.headers.get('Accept', '')
        )
        if is_json:
            return JsonResponse({'status': 'error', 'errors': form.errors}, status=400)
        return super().form_invalid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        item_form = kwargs.get('form')
        if item_form:
            context['item_form'] = item_form
        context['form'] = ContractScheduleForm()
        return context


class ContractScheduleItemUpdateView(LoginRequiredMixin, UpdateView):
    model = ContractScheduleItem
    form_class = ContractScheduleItemForm
    template_name = 'core/operations_contracts.html'

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            item = self.get_object()
            return JsonResponse({
                'id': item.pk,
                'schedule_id': item.schedule_id,
                'item_code': item.item_code,
                'description': item.description,
                'service_category': item.service_category,
                'agreed_unit_rate': str(item.agreed_unit_rate),
                'max_authorized_quantity': str(item.max_authorized_quantity),
                'consumed_quantity': str(item.consumed_quantity),
                'unit_of_measure': item.unit_of_measure,
                'is_active': item.is_active,
            })
        return redirect('core:operations_contracts')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if self.object and hasattr(self.object, 'schedule'):
            try:
                kwargs['schedule'] = self.object.schedule
            except (ObjectDoesNotExist, AttributeError):
                pass
        return kwargs

    def form_valid(self, form):
        item = form.save(commit=False)
        if not item.schedule_id and self.get_object().schedule_id:
            item.schedule_id = self.get_object().schedule_id
        try:
            item.save()
        except IntegrityError:
            form.add_error('item_code', f"Item code '{item.item_code}' is already registered for this schedule.")
            return self.form_invalid(form)
        messages.success(self.request, f"Scope item '{item.item_code}' updated successfully.")
        is_json = (
            self.request.headers.get('x-requested-with') == 'XMLHttpRequest' or
            'application/json' in self.request.headers.get('Accept', '')
        )
        if is_json:
            return JsonResponse({'status': 'ok', 'id': item.pk, 'item_code': item.item_code})
        return redirect('core:operations_contracts')

    def form_invalid(self, form):
        for field, errors in form.errors.items():
            for err in errors:
                messages.error(self.request, err)
        is_json = (
            self.request.headers.get('x-requested-with') == 'XMLHttpRequest' or
            'application/json' in self.request.headers.get('Accept', '')
        )
        if is_json:
            return JsonResponse({'status': 'error', 'errors': form.errors}, status=400)
        return redirect('core:operations_contracts')


class ContractScheduleItemDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        item = get_object_or_404(ContractScheduleItem, pk=pk)
        action = request.POST.get('action', 'deactivate')
        if action == 'hard_delete':
            code = item.item_code
            item.delete()
            messages.success(request, f"Scope item '{code}' deleted.")
        else:
            item.is_active = False
            item.save()
            messages.success(request, f"Scope item '{item.item_code}' deactivated.")
        return redirect('core:operations_contracts')


# ------------------------------------------------------------------------------
# 2. Suppliers & Vendors Views
# ------------------------------------------------------------------------------

class SupplierContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'suppliers' not in context:
            qs = Supplier.objects.all()
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            stype = self.request.GET.get('type', '').strip()
            if q:
                qs = qs.filter(
                    Q(name__icontains=q) |
                    Q(code__icontains=q) |
                    Q(contact_person__icontains=q) |
                    Q(phone__icontains=q) |
                    Q(email__icontains=q)
                )
            if status == 'active':
                qs = qs.filter(is_active=True)
            elif status == 'inactive':
                qs = qs.filter(is_active=False)
            if stype:
                qs = qs.filter(supplier_type=stype)
            context['suppliers'] = qs.order_by('code')[:20]
        if 'form' not in context:
            context['form'] = SupplierForm()
        context['supplier_types'] = Supplier.SUPPLIER_TYPE_CHOICES
        context['total_count'] = Supplier.objects.count()
        context['active_count'] = Supplier.objects.filter(is_active=True).count()
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_status'] = self.request.GET.get('status', '').strip()
        context['status_filter'] = self.request.GET.get('status', '').strip()
        context['selected_type'] = self.request.GET.get('type', '').strip()
        return context


class SupplierListView(LoginRequiredMixin, SupplierContextMixin, ListView):
    model = Supplier
    template_name = 'core/operations_suppliers.html'
    context_object_name = 'suppliers'
    paginate_by = 20

    def get_queryset(self):
        qs = Supplier.objects.all()
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        stype = self.request.GET.get('type', '').strip()

        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(code__icontains=q) |
                Q(contact_person__icontains=q) |
                Q(phone__icontains=q) |
                Q(email__icontains=q)
            )
        if status == 'active':
            qs = qs.filter(is_active=True)
        elif status == 'inactive':
            qs = qs.filter(is_active=False)
        if stype:
            qs = qs.filter(supplier_type=stype)

        return qs.order_by('code')


class SupplierCreateView(LoginRequiredMixin, SupplierContextMixin, OperationsAuditFormMixin, CreateView):
    model = Supplier
    form_class = SupplierForm
    template_name = 'core/operations_suppliers.html'
    entity_label = "Supplier"

    def get_success_url(self):
        return reverse('core:operations_suppliers')


class SupplierUpdateView(LoginRequiredMixin, SupplierContextMixin, OperationsAuditFormMixin, UpdateView):
    model = Supplier
    form_class = SupplierForm
    template_name = 'core/operations_suppliers.html'
    entity_label = "Supplier"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            s = self.get_object()
            return JsonResponse({
                'id': s.pk,
                'code': s.code,
                'name': s.name,
                'supplier_type': s.supplier_type,
                'contact_person': s.contact_person,
                'email': s.email,
                'phone': s.phone,
                'tax_id': s.tax_id,
                'payment_terms_days': s.payment_terms_days,
                'is_active': s.is_active,
            })
        return redirect('core:operations_suppliers')

    def get_success_url(self):
        return reverse('core:operations_suppliers')


class SupplierDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        supplier = get_object_or_404(Supplier, pk=pk)
        action = request.POST.get('action', 'deactivate')

        if action == 'hard_delete':
            try:
                name = str(supplier)
                supplier.delete()
                messages.success(request, f"Supplier '{name}' was permanently deleted.")
            except ProtectedError as e:
                supplier.is_active = False
                supplier.updated_by = request.user
                supplier.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete '{supplier}' because it has {len(e.protected_objects)} "
                    f"dependent bills or deals. It has been marked inactive instead."
                )
        else:
            supplier.is_active = False
            supplier.updated_by = request.user
            supplier.save()
            messages.success(request, f"Supplier '{supplier.name}' was marked inactive.")

        return redirect('core:operations_suppliers')


# ------------------------------------------------------------------------------
# 3. Drivers & Heavy Fleet Views (Unified Hub)
# ------------------------------------------------------------------------------

class DriverFleetContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tab = self.request.GET.get('tab', 'drivers').lower()
        if tab not in ['drivers', 'vehicles']:
            tab = 'drivers'
        context['active_tab'] = tab

        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        vtype = self.request.GET.get('vtype', '').strip()
        context['search_query'] = q
        context['selected_status'] = status
        context['selected_vtype'] = vtype

        # Drivers Queryset
        drivers_qs = Driver.objects.prefetch_related('assigned_vehicles').all()
        if q:
            drivers_qs = drivers_qs.filter(
                Q(name__icontains=q) |
                Q(phone__icontains=q) |
                Q(national_id__icontains=q) |
                Q(license_number__icontains=q) |
                Q(carrier_company__icontains=q)
            )
        if status == 'active':
            drivers_qs = drivers_qs.filter(is_active=True)
        elif status == 'inactive':
            drivers_qs = drivers_qs.filter(is_active=False)
        drivers_qs = drivers_qs.order_by('name')

        # Vehicles Queryset
        vehicles_qs = Vehicle.objects.select_related('assigned_driver').all()
        if q:
            vehicles_qs = vehicles_qs.filter(
                Q(plate_number__icontains=q) |
                Q(carrier_company__icontains=q) |
                Q(capacity__icontains=q) |
                Q(assigned_driver__name__icontains=q)
            )
        if status == 'active':
            vehicles_qs = vehicles_qs.filter(is_active=True)
        elif status == 'inactive':
            vehicles_qs = vehicles_qs.filter(is_active=False)
        if vtype:
            vehicles_qs = vehicles_qs.filter(vehicle_type=vtype)
        vehicles_qs = vehicles_qs.order_by('plate_number')

        # Pagination per tab
        page = self.request.GET.get('page', 1)
        if tab == 'drivers':
            paginator = Paginator(drivers_qs, 20)
            context['drivers'] = paginator.get_page(page)
            context['vehicles'] = vehicles_qs[:20]
        else:
            paginator = Paginator(vehicles_qs, 20)
            context['vehicles'] = paginator.get_page(page)
            context['drivers'] = drivers_qs[:20]

        # Forms and metadata
        if 'driver_form' not in context:
            context['driver_form'] = DriverForm()
        if 'vehicle_form' not in context:
            context['vehicle_form'] = VehicleForm()
        context['vehicle_types'] = Vehicle.VehicleType.choices
        context['drivers_count'] = Driver.objects.count()
        context['active_drivers_count'] = Driver.objects.filter(is_active=True).count()
        context['vehicles_count'] = Vehicle.objects.count()
        context['active_vehicles_count'] = Vehicle.objects.filter(is_active=True).count()
        return context


class DriverFleetListView(LoginRequiredMixin, DriverFleetContextMixin, TemplateView):
    template_name = 'core/operations_drivers.html'


class DriverCreateView(LoginRequiredMixin, DriverFleetContextMixin, OperationsAuditFormMixin, CreateView):
    model = Driver
    form_class = DriverForm
    template_name = 'core/operations_drivers.html'
    entity_label = "Driver"

    def get_success_url(self):
        return reverse('core:operations_drivers')


class DriverUpdateView(LoginRequiredMixin, DriverFleetContextMixin, OperationsAuditFormMixin, UpdateView):
    model = Driver
    form_class = DriverForm
    template_name = 'core/operations_drivers.html'
    entity_label = "Driver"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            d = self.get_object()
            return JsonResponse({
                'id': d.pk,
                'name': d.name,
                'phone': d.phone,
                'national_id': d.national_id,
                'license_number': d.license_number,
                'carrier_company': d.carrier_company,
                'is_active': d.is_active,
                'notes': d.notes,
            })
        return redirect('core:operations_drivers')

    def get_success_url(self):
        return reverse('core:operations_drivers')


class DriverDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        driver = get_object_or_404(Driver, pk=pk)
        action = request.POST.get('action', 'deactivate')

        if action == 'hard_delete':
            try:
                name = driver.name
                driver.delete()
                messages.success(request, f"Driver '{name}' was permanently deleted.")
            except ProtectedError as e:
                driver.is_active = False
                driver.updated_by = request.user
                driver.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete driver '{driver}': {len(e.protected_objects)} related records exist. "
                    f"Driver marked inactive instead."
                )
        else:
            driver.is_active = False
            driver.updated_by = request.user
            driver.save()
            messages.success(request, f"Driver '{driver.name}' marked inactive.")

        return redirect('core:operations_drivers')


class VehicleCreateView(LoginRequiredMixin, DriverFleetContextMixin, OperationsAuditFormMixin, CreateView):
    model = Vehicle
    form_class = VehicleForm
    template_name = 'core/operations_drivers.html'
    entity_label = "Vehicle"

    def get_success_url(self):
        return reverse('core:operations_drivers')


class VehicleUpdateView(LoginRequiredMixin, DriverFleetContextMixin, OperationsAuditFormMixin, UpdateView):
    model = Vehicle
    form_class = VehicleForm
    template_name = 'core/operations_drivers.html'
    entity_label = "Vehicle"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            v = self.get_object()
            return JsonResponse({
                'id': v.pk,
                'plate_number': v.plate_number,
                'vehicle_type': v.vehicle_type,
                'carrier_company': v.carrier_company,
                'capacity': v.capacity,
                'assigned_driver': v.assigned_driver_id,
                'is_active': v.is_active,
                'notes': v.notes,
            })
        return redirect('core:operations_drivers')

    def get_success_url(self):
        return reverse('core:operations_drivers')


class VehicleDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        vehicle = get_object_or_404(Vehicle, pk=pk)
        action = request.POST.get('action', 'deactivate')

        if action == 'hard_delete':
            try:
                plate = vehicle.plate_number
                vehicle.delete()
                messages.success(request, f"Vehicle '{plate}' permanently deleted.")
            except ProtectedError as e:
                vehicle.is_active = False
                vehicle.updated_by = request.user
                vehicle.save()
                messages.warning(request, f"Vehicle '{vehicle.plate_number}' deactivated due to dependencies.")
        else:
            vehicle.is_active = False
            vehicle.updated_by = request.user
            vehicle.save()
            messages.success(request, f"Vehicle '{vehicle.plate_number}' deactivated.")

        return redirect('core:operations_drivers')


# ------------------------------------------------------------------------------
# 4. Petroleum Operators / Clients Views
# ------------------------------------------------------------------------------

class ClientContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'clients' not in context:
            qs = Client.objects.all()
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            currency = self.request.GET.get('currency', '').strip()
            if q:
                qs = qs.filter(
                    Q(name__icontains=q) |
                    Q(code__icontains=q) |
                    Q(contact_person__icontains=q) |
                    Q(email__icontains=q) |
                    Q(phone__icontains=q)
                )
            if status == 'active':
                qs = qs.filter(is_active=True)
            elif status == 'inactive':
                qs = qs.filter(is_active=False)
            if currency:
                qs = qs.filter(default_currency=currency)
            context['clients'] = qs.order_by('code')[:20]
        if 'form' not in context:
            context['form'] = ClientForm()
        context['currencies'] = Client.CURRENCY_CHOICES
        context['total_count'] = Client.objects.count()
        context['active_count'] = Client.objects.filter(is_active=True).count()
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_status'] = self.request.GET.get('status', '').strip()
        context['status_filter'] = self.request.GET.get('status', '').strip()
        context['selected_currency'] = self.request.GET.get('currency', '').strip()
        return context


class ClientListView(LoginRequiredMixin, ClientContextMixin, ListView):
    model = Client
    template_name = 'core/operations_clients.html'
    context_object_name = 'clients'
    paginate_by = 20

    def get_queryset(self):
        qs = Client.objects.all()
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        currency = self.request.GET.get('currency', '').strip()

        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(code__icontains=q) |
                Q(contact_person__icontains=q) |
                Q(email__icontains=q) |
                Q(phone__icontains=q)
            )
        if status == 'active':
            qs = qs.filter(is_active=True)
        elif status == 'inactive':
            qs = qs.filter(is_active=False)
        if currency:
            qs = qs.filter(default_currency=currency)

        return qs.order_by('code')


class ClientCreateView(LoginRequiredMixin, ClientContextMixin, OperationsAuditFormMixin, CreateView):
    model = Client
    form_class = ClientForm
    template_name = 'core/operations_clients.html'
    entity_label = "Client"

    def get_success_url(self):
        return reverse('core:operations_clients')


class ClientUpdateView(LoginRequiredMixin, ClientContextMixin, OperationsAuditFormMixin, UpdateView):
    model = Client
    form_class = ClientForm
    template_name = 'core/operations_clients.html'
    entity_label = "Client"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            c = self.get_object()
            return JsonResponse({
                'id': c.pk,
                'code': c.code,
                'name': c.name,
                'contact_person': c.contact_person,
                'email': c.email,
                'phone': c.phone,
                'billing_address': c.billing_address,
                'tax_id': c.tax_id,
                'default_currency': c.default_currency,
                'payment_terms_days': c.payment_terms_days,
                'is_active': c.is_active,
            })
        return redirect('core:operations_clients')

    def get_success_url(self):
        return reverse('core:operations_clients')


class ClientDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        client = get_object_or_404(Client, pk=pk)
        action = request.POST.get('action', 'deactivate')

        if action == 'hard_delete':
            try:
                name = str(client)
                client.delete()
                messages.success(request, f"Client '{name}' permanently deleted.")
            except ProtectedError as e:
                client.is_active = False
                client.updated_by = request.user
                client.save()
                messages.warning(
                    request,
                    f"Cannot permanently delete '{client}' because {len(e.protected_objects)} "
                    f"related project(s), contract(s), or invoice(s) exist. Client deactivated instead."
                )
        else:
            client.is_active = False
            client.updated_by = request.user
            client.save()
            messages.success(request, f"Client '{client.name}' deactivated.")

        return redirect('core:operations_clients')


# ------------------------------------------------------------------------------
# 5. Field Concessions & Rigs / Sites Views
# ------------------------------------------------------------------------------

class SiteContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'sites' not in context:
            qs = Site.objects.select_related('client', 'project').all()
            q = self.request.GET.get('q', '').strip()
            region = self.request.GET.get('region', '').strip()
            client_id = self.request.GET.get('client', '').strip()
            offshore = self.request.GET.get('offshore', '').strip()
            if q:
                qs = qs.filter(
                    Q(name__icontains=q) |
                    Q(code__icontains=q) |
                    Q(region__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(project__name__icontains=q)
                )
            if region:
                qs = qs.filter(region=region)
            if client_id:
                qs = qs.filter(client_id=client_id)
            if offshore == 'true':
                qs = qs.filter(is_offshore=True)
            elif offshore == 'false':
                qs = qs.filter(is_offshore=False)
            context['sites'] = qs.order_by('region', 'name')[:20]
        if 'form' not in context:
            context['form'] = SiteForm()
        context['regions'] = Site.REGION_CHOICES
        context['clients'] = Client.objects.all().order_by('name')
        context['projects'] = Project.objects.all().order_by('name')
        context['total_count'] = Site.objects.count()
        context['offshore_count'] = Site.objects.filter(is_offshore=True).count()
        context['onshore_count'] = Site.objects.filter(is_offshore=False).count()
        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_region'] = self.request.GET.get('region', '').strip()
        context['selected_client'] = self.request.GET.get('client', '').strip()
        context['selected_offshore'] = self.request.GET.get('offshore', '').strip()
        return context


class SiteListView(LoginRequiredMixin, SiteContextMixin, ListView):
    model = Site
    template_name = 'core/operations_sites.html'
    context_object_name = 'sites'
    paginate_by = 20

    def get_queryset(self):
        qs = Site.objects.select_related('client', 'project').all()
        q = self.request.GET.get('q', '').strip()
        region = self.request.GET.get('region', '').strip()
        client_id = self.request.GET.get('client', '').strip()
        offshore = self.request.GET.get('offshore', '').strip()

        if q:
            qs = qs.filter(
                Q(name__icontains=q) |
                Q(code__icontains=q) |
                Q(region__icontains=q) |
                Q(client__name__icontains=q) |
                Q(project__name__icontains=q)
            )
        if region:
            qs = qs.filter(region=region)
        if client_id:
            qs = qs.filter(client_id=client_id)
        if offshore == 'true':
            qs = qs.filter(is_offshore=True)
        elif offshore == 'false':
            qs = qs.filter(is_offshore=False)

        return qs.order_by('region', 'name')


class SiteCreateView(LoginRequiredMixin, SiteContextMixin, OperationsAuditFormMixin, CreateView):
    model = Site
    form_class = SiteForm
    template_name = 'core/operations_sites.html'
    entity_label = "Rig / Concession Site"

    def get_success_url(self):
        return reverse('core:operations_sites')


class SiteUpdateView(LoginRequiredMixin, SiteContextMixin, OperationsAuditFormMixin, UpdateView):
    model = Site
    form_class = SiteForm
    template_name = 'core/operations_sites.html'
    entity_label = "Rig / Concession Site"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json':
            st = self.get_object()
            return JsonResponse({
                'id': st.pk,
                'code': st.code,
                'name': st.name,
                'client': st.client_id,
                'project': st.project_id,
                'region': st.region,
                'coordinates': st.coordinates,
                'is_offshore': st.is_offshore,
            })
        return redirect('core:operations_sites')

    def get_success_url(self):
        return reverse('core:operations_sites')


class SiteDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        site = get_object_or_404(Site, pk=pk)
        try:
            name = str(site)
            site.delete()
            messages.success(request, f"Site '{name}' was successfully deleted.")
        except ProtectedError as e:
            messages.error(
                request,
                f"Cannot delete Site '{site}': it is referenced by {len(e.protected_objects)} "
                f"active records (such as site custody floats). Please reassign or clear these dependencies first."
            )
        return redirect('core:operations_sites')


# ------------------------------------------------------------------------------
# 6. Petroleum Client Projects Master Data Views
# ------------------------------------------------------------------------------

class ProjectContextMixin:
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if 'projects' not in context:
            qs = Project.objects.select_related('client', 'branch').all()
            q = self.request.GET.get('q', '').strip()
            status = self.request.GET.get('status', '').strip()
            client_id = self.request.GET.get('client', '').strip()
            branch_id = self.request.GET.get('branch', '').strip()

            if q:
                qs = qs.filter(
                    Q(code__icontains=q) |
                    Q(name__icontains=q) |
                    Q(client__name__icontains=q) |
                    Q(branch__name__icontains=q)
                )
            if status:
                qs = qs.filter(status=status)
            if client_id:
                qs = qs.filter(client_id=client_id)
            if branch_id:
                qs = qs.filter(branch_id=branch_id)

            context['projects'] = qs.order_by('-start_date', 'code')[:20]

        if 'form' not in context:
            context['form'] = ProjectForm()

        context['clients'] = Client.objects.all().order_by('name')
        context['branches'] = Branch.objects.filter(is_active=True).order_by('name')
        context['status_choices'] = Project.STATUS_CHOICES
        context['total_count'] = Project.objects.count()
        context['active_count'] = Project.objects.filter(status='ACTIVE').count()
        context['planning_count'] = Project.objects.filter(status='PLANNING').count()
        context['completed_count'] = Project.objects.filter(status='COMPLETED').count()
        context['total_budget_usd'] = Project.objects.aggregate(t=Sum('budget_usd'))['t'] or Decimal('0.00')

        context['search_query'] = self.request.GET.get('q', '').strip()
        context['selected_status'] = self.request.GET.get('status', '').strip()
        context['selected_client'] = self.request.GET.get('client', '').strip()
        context['selected_branch'] = self.request.GET.get('branch', '').strip()
        return context


class ProjectListView(LoginRequiredMixin, ProjectContextMixin, ListView):
    model = Project
    template_name = 'core/operations_projects.html'
    context_object_name = 'projects'
    paginate_by = 20

    def get_queryset(self):
        qs = Project.objects.select_related('client', 'branch').all()
        q = self.request.GET.get('q', '').strip()
        status = self.request.GET.get('status', '').strip()
        client_id = self.request.GET.get('client', '').strip()
        branch_id = self.request.GET.get('branch', '').strip()

        if q:
            qs = qs.filter(
                Q(code__icontains=q) |
                Q(name__icontains=q) |
                Q(client__name__icontains=q) |
                Q(branch__name__icontains=q)
            )
        if status:
            qs = qs.filter(status=status)
        if client_id:
            qs = qs.filter(client_id=client_id)
        if branch_id:
            qs = qs.filter(branch_id=branch_id)

        return qs.order_by('-start_date', 'code')


class ProjectCreateView(LoginRequiredMixin, ProjectContextMixin, OperationsAuditFormMixin, CreateView):
    model = Project
    form_class = ProjectForm
    template_name = 'core/operations_projects.html'
    entity_label = "Commercial Project"

    def get_success_url(self):
        return reverse('core:operations_projects')


class ProjectUpdateView(LoginRequiredMixin, ProjectContextMixin, OperationsAuditFormMixin, UpdateView):
    model = Project
    form_class = ProjectForm
    template_name = 'core/operations_projects.html'
    entity_label = "Commercial Project"

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json' or request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':
            prj = self.get_object()
            return JsonResponse({
                'id': prj.pk,
                'code': prj.code,
                'name': prj.name,
                'client': prj.client_id,
                'branch': prj.branch_id,
                'start_date': prj.start_date.isoformat() if prj.start_date else '',
                'end_date': prj.end_date.isoformat() if prj.end_date else '',
                'budget_usd': str(prj.budget_usd),
                'status': prj.status,
            })
        return redirect('core:operations_projects')

    def get_success_url(self):
        return reverse('core:operations_projects')


class ProjectDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        project = get_object_or_404(Project, pk=pk)
        try:
            name = str(project)
            project.delete()
            messages.success(request, f"Project '{name}' was successfully deleted.")
        except ProtectedError as e:
            messages.error(
                request,
                f"Cannot delete Project '{project}': it is referenced by {len(e.protected_objects)} "
                f"active records (contracts, invoices, or sites). Please clear or reassign dependencies first."
            )
        return redirect('core:operations_projects')




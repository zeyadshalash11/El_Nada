import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum, Q, F, ProtectedError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.generic import ListView, DetailView, View, CreateView, UpdateView

from apps.core.models import Branch
from .models import ItemCategory, InventoryItem, WarehouseStock, StockMovement
from .forms import InventoryItemForm, WarehouseStockForm, StockMovementForm


class InventoryItemListView(LoginRequiredMixin, ListView):
    model = InventoryItem
    template_name = 'inventory_supplies/item_list.html'
    context_object_name = 'items'
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset().select_related('category').prefetch_related('warehouse_stocks__branch')
        search = self.request.GET.get('search', '').strip()
        category = self.request.GET.get('category', '').strip()
        uom = self.request.GET.get('uom', '').strip()
        low_stock = self.request.GET.get('low_stock', '').strip()
        branch_id = self.request.GET.get('branch', '').strip()
        yard_only = self.request.GET.get('yard_only', '').strip()

        # Active branch resolution
        active_branch_id = self.request.session.get('active_branch_id')
        if not active_branch_id and getattr(self.request.user, 'branch', None):
            active_branch_id = self.request.user.branch_id

        if yard_only in ['1', 'true', 'yes'] and active_branch_id:
            branch_id = str(active_branch_id)

        if search:
            qs = qs.filter(
                Q(item_code__icontains=search) |
                Q(name__icontains=search) |
                Q(part_number__icontains=search) |
                Q(manufacturer__icontains=search) |
                Q(description__icontains=search)
            )
        if category:
            if category.isdigit():
                qs = qs.filter(Q(category__code=category) | Q(category__id=int(category)))
            else:
                qs = qs.filter(category__code=category)
        if uom:
            qs = qs.filter(unit_of_measure=uom)
        if branch_id:
            qs = qs.filter(warehouse_stocks__branch_id=branch_id).distinct()

        # Low stock filter
        if low_stock in ['1', 'true', 'yes']:
            qs = qs.annotate(
                annotated_total_stock=Sum('warehouse_stocks__quantity_on_hand')
            ).filter(
                Q(annotated_total_stock__lte=F('minimum_reorder_level')) |
                Q(annotated_total_stock__isnull=True)
            )

        return qs.order_by('category', 'item_code')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['categories'] = ItemCategory.objects.filter(is_active=True).order_by('name')
        context['uom_choices'] = InventoryItem.UnitOfMeasure.choices
        context['currency_choices'] = InventoryItem.Currency.choices
        context['branches'] = Branch.objects.filter(is_active=True)
        context['form'] = InventoryItemForm()

        # Active branch from session or context
        active_branch_id = self.request.session.get('active_branch_id')
        active_branch = None
        if active_branch_id:
            active_branch = Branch.objects.filter(id=active_branch_id, is_active=True).first()
        if not active_branch and getattr(self.request.user, 'branch', None):
            active_branch = self.request.user.branch
        if not active_branch:
            active_branch = Branch.objects.filter(is_active=True).first()
        context['active_branch'] = active_branch
        context['selected_branch_id'] = self.request.GET.get('branch', '')
        context['yard_only'] = self.request.GET.get('yard_only', '')

        # KPI Metrics
        all_items = InventoryItem.objects.filter(is_active=True)
        context['total_items_count'] = all_items.count()

        # Yard-specific stock metrics
        if active_branch:
            branch_stocks = WarehouseStock.objects.filter(branch=active_branch)
            context['active_branch_total_units'] = branch_stocks.aggregate(total=Sum('quantity_on_hand'))['total'] or 0
            context['active_branch_stock_count'] = branch_stocks.filter(quantity_on_hand__gt=0).count()
            context['active_branch_low_stock_count'] = branch_stocks.filter(
                quantity_on_hand__lte=F('inventory_item__minimum_reorder_level')
            ).count()
        else:
            context['active_branch_total_units'] = 0
            context['active_branch_stock_count'] = 0
            context['active_branch_low_stock_count'] = 0

        # Global Low stock count & valuation
        low_stock_count = 0
        total_valuation_usd = Decimal('0.00')
        for item in all_items.prefetch_related('warehouse_stocks'):
            tot = item.total_stock
            if tot <= item.minimum_reorder_level:
                low_stock_count += 1
            if item.currency == InventoryItem.Currency.USD:
                total_valuation_usd += (tot * item.unit_cost)
            elif item.currency == InventoryItem.Currency.EGP:
                total_valuation_usd += ((tot * item.unit_cost) / Decimal('50.0'))

        # Active yard valuation
        active_branch_valuation_usd = Decimal('0.00')
        if active_branch:
            for ws in branch_stocks.select_related('inventory_item'):
                cost = ws.inventory_item.unit_cost
                qty = ws.quantity_on_hand
                if ws.inventory_item.currency == InventoryItem.Currency.USD:
                    active_branch_valuation_usd += (qty * cost)
                elif ws.inventory_item.currency == InventoryItem.Currency.EGP:
                    active_branch_valuation_usd += ((qty * cost) / Decimal('50.0'))
        context['active_branch_valuation_usd'] = active_branch_valuation_usd

        # Attach active branch stock to each item on the current page
        active_id = active_branch.id if active_branch else None
        for item in context['items']:
            item.active_branch_stock = item.get_stock_at_branch(active_id)

        return context


class InventoryItemDetailView(LoginRequiredMixin, DetailView):
    model = InventoryItem
    template_name = 'inventory_supplies/item_detail.html'
    context_object_name = 'item'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        item = self.get_object()

        # Active branch context
        active_branch_id = self.request.session.get('active_branch_id')
        active_branch = None
        if active_branch_id:
            active_branch = Branch.objects.filter(id=active_branch_id).first()
        if not active_branch and getattr(self.request.user, 'branch', None):
            active_branch = self.request.user.branch
        context['active_branch'] = active_branch

        # Warehouse stocks with all branches
        stocks = list(item.warehouse_stocks.select_related('branch').all())
        context['stocks'] = stocks
        context['total_stock'] = item.total_stock
        context['is_low_stock'] = item.is_low_stock

        # Calculate valuation for this item
        context['total_item_valuation'] = item.total_stock * item.unit_cost

        # Movements
        context['movements'] = item.movements.select_related(
            'source_branch', 'destination_branch', 'created_by'
        ).order_by('-movement_date', '-created_at')[:30]

        # All branches for quick movement modal/form
        context['branches'] = Branch.objects.filter(is_active=True)
        context['movement_types'] = StockMovement.MovementType.choices

        return context


class StockMovementCreateView(LoginRequiredMixin, View):
    """
    Handles recording single and multi-item batch stock movements:
    receipts (Stock In), rig dispatches (Stock Out), inter-yard transfers, and audit adjustments.
    Includes atomic validation across multiple line items and calendar grid date/time picker.
    """
    model = StockMovement
    fields = [
        'inventory_item',
        'movement_type',
        'source_branch',
        'destination_branch',
        'quantity',
        'reference_number',
        'movement_date',
        'notes',
    ]
    template_name = 'inventory_supplies/stockmovement_form.html'

    def get_active_branch(self, request):
        active_branch_id = request.session.get('active_branch_id')
        active_branch = None
        if active_branch_id:
            active_branch = Branch.objects.filter(id=active_branch_id, is_active=True).first()
        if not active_branch and getattr(request.user, 'branch', None) and request.user.branch.is_active:
            active_branch = request.user.branch
        if not active_branch:
            active_branch = Branch.objects.filter(is_active=True).first()
        return active_branch

    def build_context(self, request, form_data=None, line_items=None, errors=None):
        active_branch = self.get_active_branch(request)
        branches = list(Branch.objects.filter(is_active=True))
        all_items = list(InventoryItem.objects.filter(is_active=True).select_related('category').prefetch_related('warehouse_stocks__branch').order_by('category__name', 'name'))

        # Prepare item lookup metadata for dynamic Alpine UI (stock per branch)
        items_meta = []
        for itm in all_items:
            stock_map = {str(ws.branch_id): float(ws.quantity_on_hand) for ws in itm.warehouse_stocks.all()}
            items_meta.append({
                'id': itm.id,
                'code': itm.item_code,
                'name': itm.name,
                'uom': itm.get_unit_of_measure_display(),
                'stocks': stock_map,
                'category': itm.category.name,
            })

        # Selected item pre-fill (e.g. ?item=...)
        item_param = request.GET.get('item') or request.GET.get('inventory_item')
        selected_item = None
        if item_param:
            selected_item = InventoryItem.objects.filter(pk=item_param).first()

        # Default form data
        if form_data is None:
            now_str = timezone.now().strftime('%Y-%m-%d %H:%M:%S')
            active_id = str(active_branch.id) if active_branch else ''
            form_data = {
                'movement_type': 'STOCK_IN',
                'source_branch': '',
                'destination_branch': active_id,
                'reference_number': '',
                'movement_date': now_str,
                'notes': '',
            }

        # Line items list for Alpine
        if line_items is None:
            if selected_item:
                line_items = [{
                    'item_id': str(selected_item.id),
                    'quantity': '',
                    'notes': '',
                    'uom': selected_item.get_unit_of_measure_display(),
                    'code': selected_item.item_code,
                    'name': selected_item.name,
                }]
            else:
                line_items = [{
                    'item_id': '',
                    'quantity': '',
                    'notes': '',
                    'uom': '',
                    'code': '',
                    'name': '',
                }]

        return {
            'branches': branches,
            'active_branch': active_branch,
            'inventory_items': all_items,
            'items_meta_json': json.dumps(items_meta),
            'movement_types': StockMovement.MovementType.choices,
            'selected_item': selected_item,
            'form_data': form_data,
            'initial_items_json': json.dumps(line_items),
            'errors': errors or [],
        }

    def get(self, request, *args, **kwargs):
        context = self.build_context(request)
        return render(request, self.template_name, context)

    def post(self, request, *args, **kwargs):
        errors = []
        movement_type = request.POST.get('movement_type', '').strip()
        source_branch_id = request.POST.get('source_branch', '').strip() or None
        destination_branch_id = request.POST.get('destination_branch', '').strip() or None
        reference_number = request.POST.get('reference_number', '').strip()
        movement_date_raw = request.POST.get('movement_date', '').strip()
        header_notes = request.POST.get('notes', '').strip()

        # Parse movement date
        movement_date = timezone.now()
        if movement_date_raw:
            parsed = parse_datetime(movement_date_raw)
            if parsed:
                movement_date = timezone.make_aware(parsed) if timezone.is_naive(parsed) else parsed
            else:
                for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
                    try:
                        dt = datetime.strptime(movement_date_raw, fmt)
                        movement_date = timezone.make_aware(dt) if timezone.is_naive(dt) else dt
                        break
                    except ValueError:
                        continue

        # Validate movement type
        valid_types = [c[0] for c in StockMovement.MovementType.choices]
        if movement_type not in valid_types:
            errors.append("Please select a valid movement type.")

        # Resolve branches
        source_branch = None
        destination_branch = None
        if source_branch_id:
            source_branch = Branch.objects.filter(pk=source_branch_id, is_active=True).first()
            if not source_branch:
                errors.append("Invalid source yard selected.")
        if destination_branch_id:
            destination_branch = Branch.objects.filter(pk=destination_branch_id, is_active=True).first()
            if not destination_branch:
                errors.append("Invalid destination yard selected.")

        # Branch movement rules
        if movement_type == StockMovement.MovementType.TRANSFER:
            if not source_branch:
                errors.append("Source yard is required for yard-to-yard transfer.")
            if not destination_branch:
                errors.append("Destination yard is required for yard-to-yard transfer.")
            if source_branch and destination_branch and source_branch == destination_branch:
                errors.append("Source and destination yards cannot be identical.")
        elif movement_type == StockMovement.MovementType.STOCK_OUT:
            if not source_branch:
                errors.append("Source yard is required for stock out / issuance.")
        elif movement_type == StockMovement.MovementType.STOCK_IN:
            if not destination_branch:
                errors.append("Destination yard is required for stock in / receipt.")
        elif movement_type == StockMovement.MovementType.ADJUSTMENT:
            if not source_branch and not destination_branch:
                errors.append("Either source or destination yard must be specified for stock adjustment.")

        # Extract line items
        # Check both multi-row arrays (item_id[] / quantity[]) and single fields (inventory_item / quantity)
        item_ids = request.POST.getlist('item_id[]') or request.POST.getlist('item_id')
        quantities = request.POST.getlist('quantity[]') or request.POST.getlist('quantity')
        row_notes = request.POST.getlist('row_notes[]') or request.POST.getlist('row_notes')

        if not item_ids and request.POST.get('inventory_item'):
            item_ids = [request.POST.get('inventory_item')]
            quantities = [request.POST.get('quantity', '')]
            row_notes = [request.POST.get('row_notes', '')]

        raw_rows = []
        for i in range(max(len(item_ids), len(quantities))):
            i_id = item_ids[i].strip() if i < len(item_ids) and item_ids[i] else ''
            q_val = quantities[i].strip() if i < len(quantities) and quantities[i] else ''
            n_val = row_notes[i].strip() if i < len(row_notes) and row_notes[i] else ''
            if i_id or q_val:
                raw_rows.append({'item_id': i_id, 'quantity': q_val, 'notes': n_val})

        if not raw_rows:
            errors.append("Please specify at least one inventory item and quantity to move.")

        # Validate line items & check stock availability
        parsed_rows = []
        totals_by_item = {}
        items_cache = {}

        for idx, row in enumerate(raw_rows, start=1):
            item_id = row['item_id']
            qty_raw = row['quantity']

            if not item_id:
                errors.append(f"Row {idx}: Inventory item must be selected.")
                continue

            try:
                item_obj = InventoryItem.objects.filter(pk=item_id, is_active=True).first()
                if not item_obj:
                    errors.append(f"Row {idx}: Selected inventory item not found.")
                    continue
                items_cache[item_id] = item_obj
            except Exception:
                errors.append(f"Row {idx}: Invalid item ID.")
                continue

            try:
                qty_dec = Decimal(qty_raw)
                if qty_dec <= Decimal('0.00'):
                    errors.append(f"Row {idx} ({item_obj.item_code}): Quantity must be greater than zero.")
                    continue
            except (InvalidOperation, TypeError):
                errors.append(f"Row {idx} ({item_obj.item_code}): Please enter a valid numeric quantity.")
                continue

            totals_by_item[item_id] = totals_by_item.get(item_id, Decimal('0.00')) + qty_dec
            parsed_rows.append({
                'item': item_obj,
                'quantity': qty_dec,
                'notes': row['notes'],
            })

        # Availability check for TRANSFER, STOCK_OUT, and ADJUSTMENT (down)
        if not errors and source_branch and movement_type in [StockMovement.MovementType.TRANSFER, StockMovement.MovementType.STOCK_OUT]:
            for item_id, total_req in totals_by_item.items():
                item_obj = items_cache[item_id]
                stock = WarehouseStock.objects.filter(inventory_item=item_obj, branch=source_branch).first()
                available = stock.quantity_on_hand if stock else Decimal('0.00')
                if available < total_req:
                    errors.append(
                        f"Insufficient stock for {item_obj.item_code} ({item_obj.name}) at {source_branch.name}. "
                        f"Available: {available} {item_obj.unit_of_measure}, Requested: {total_req} {item_obj.unit_of_measure}."
                    )

        # If errors encountered, re-render form preserving user input
        if errors:
            form_data = {
                'movement_type': movement_type,
                'source_branch': source_branch_id or '',
                'destination_branch': destination_branch_id or '',
                'reference_number': reference_number,
                'movement_date': movement_date_raw or timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
                'notes': header_notes,
            }
            context = self.build_context(request, form_data=form_data, line_items=raw_rows, errors=errors)
            return render(request, self.template_name, context)

        # Atomically create all movements
        created_movements = []
        actual_source = source_branch if movement_type != StockMovement.MovementType.STOCK_IN else None
        actual_destination = destination_branch if movement_type != StockMovement.MovementType.STOCK_OUT else None
        try:
            with transaction.atomic():
                for row in parsed_rows:
                    combined_note = (row['notes'] + " | " + header_notes).strip(" |") if row['notes'] else header_notes
                    m = StockMovement.objects.create(
                        movement_type=movement_type,
                        inventory_item=row['item'],
                        source_branch=actual_source,
                        destination_branch=actual_destination,
                        quantity=row['quantity'],
                        reference_number=reference_number,
                        movement_date=movement_date,
                        notes=combined_note,
                        created_by=request.user,
                        updated_by=request.user,
                    )
                    created_movements.append(m)
        except ValidationError as val_err:
            errors = list(val_err.messages) if hasattr(val_err, 'messages') else [str(val_err)]
            form_data = {
                'movement_type': movement_type,
                'source_branch': source_branch_id or '',
                'destination_branch': destination_branch_id or '',
                'reference_number': reference_number,
                'movement_date': movement_date_raw,
                'notes': header_notes,
            }
            context = self.build_context(request, form_data=form_data, line_items=raw_rows, errors=errors)
            return render(request, self.template_name, context)

        # Success messages and redirect
        if len(created_movements) == 1:
            first_m = created_movements[0]
            messages.success(request, f"Stock movement recorded successfully for {first_m.inventory_item.item_code}.")
            return redirect('inventory_supplies:item_detail', pk=first_m.inventory_item.pk)
        else:
            ref_label = f" under ref '{reference_number}'" if reference_number else ""
            messages.success(request, f"Batch movement recorded successfully: {len(created_movements)} items processed{ref_label}.")
            return redirect('inventory_supplies:item_list')


# ==============================================================================
# Inventory Item CRUD Views (Catalog Modals)
# ==============================================================================

class InventoryItemCreateView(LoginRequiredMixin, CreateView):
    model = InventoryItem
    form_class = InventoryItemForm
    template_name = 'inventory_supplies/item_list.html'

    def form_valid(self, form):
        item = form.save(commit=False)
        item.created_by = self.request.user
        item.updated_by = self.request.user
        item.save()
        messages.success(self.request, f"Inventory item '{item.item_code} - {item.name}' added successfully to the catalog.")
        return redirect('inventory_supplies:item_list')

    def form_invalid(self, form):
        for field, errs in form.errors.items():
            for err in errs:
                messages.error(self.request, f"{field.replace('_', ' ').capitalize()}: {err}")
        return redirect('inventory_supplies:item_list')


class InventoryItemUpdateView(LoginRequiredMixin, UpdateView):
    model = InventoryItem
    form_class = InventoryItemForm
    template_name = 'inventory_supplies/item_list.html'

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json' or request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':
            item = self.get_object()
            return JsonResponse({
                'id': item.pk,
                'item_code': item.item_code,
                'name': item.name,
                'category': item.category_id,
                'part_number': item.part_number,
                'manufacturer': item.manufacturer,
                'unit_of_measure': item.unit_of_measure,
                'minimum_reorder_level': str(item.minimum_reorder_level),
                'unit_cost': str(item.unit_cost),
                'currency': item.currency,
                'is_active': item.is_active,
                'description': item.description,
            })
        return redirect('inventory_supplies:item_list')

    def form_valid(self, form):
        item = form.save(commit=False)
        item.updated_by = self.request.user
        item.save()
        messages.success(self.request, f"Inventory item '{item.item_code}' updated successfully.")
        return redirect('inventory_supplies:item_list')

    def form_invalid(self, form):
        for field, errs in form.errors.items():
            for err in errs:
                messages.error(self.request, f"{field.replace('_', ' ').capitalize()}: {err}")
        return redirect('inventory_supplies:item_list')


class InventoryItemDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        item = get_object_or_404(InventoryItem, pk=pk)
        code = item.item_code
        try:
            item.delete()
            messages.success(request, f"Inventory item '{code}' deleted successfully.")
        except ProtectedError:
            messages.error(
                request,
                f"Cannot delete item '{code}' because it is linked to active warehouse stock records or ledger movements."
            )
        return redirect('inventory_supplies:item_list')


# ==============================================================================
# Warehouse Stock CRUD Views
# ==============================================================================

class WarehouseStockListView(LoginRequiredMixin, ListView):
    model = WarehouseStock
    template_name = 'inventory_supplies/warehouse_stocks.html'
    context_object_name = 'stocks'
    paginate_by = 25

    def get_queryset(self):
        qs = WarehouseStock.objects.select_related('inventory_item__category', 'branch')
        q = self.request.GET.get('q', '').strip()
        branch_id = self.request.GET.get('branch', '').strip()
        category_id = self.request.GET.get('category', '').strip()
        low_stock = self.request.GET.get('low_stock', '').strip()

        if q:
            qs = qs.filter(
                Q(inventory_item__item_code__icontains=q) |
                Q(inventory_item__name__icontains=q) |
                Q(inventory_item__part_number__icontains=q) |
                Q(bin_location__icontains=q)
            )
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        if category_id:
            qs = qs.filter(inventory_item__category_id=category_id)
        if low_stock in ['1', 'true', 'yes']:
            qs = qs.filter(quantity_on_hand__lte=F('inventory_item__minimum_reorder_level'))

        return qs.order_by('branch__code', 'inventory_item__item_code')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_stocks = WarehouseStock.objects.select_related('inventory_item', 'branch')

        total_units = all_stocks.aggregate(total=Sum('quantity_on_hand'))['total'] or Decimal('0.00')

        # Total valuation USD (handling EGP)
        total_valuation_usd = Decimal('0.00')
        low_stock_count = 0
        for ws in all_stocks:
            item = ws.inventory_item
            qty = ws.quantity_on_hand
            cost = item.unit_cost
            if item.currency == InventoryItem.Currency.USD:
                total_valuation_usd += (qty * cost)
            elif item.currency == InventoryItem.Currency.EGP:
                total_valuation_usd += ((qty * cost) / Decimal('50.0'))
            if ws.is_low_stock:
                low_stock_count += 1

        context.update({
            'branches': Branch.objects.filter(is_active=True).order_by('name'),
            'categories': ItemCategory.objects.filter(is_active=True).order_by('name'),
            'inventory_items': InventoryItem.objects.filter(is_active=True).select_related('category').order_by('item_code'),
            'total_stocks_count': all_stocks.count(),
            'total_units_on_hand': total_units,
            'total_valuation_usd': total_valuation_usd,
            'low_stock_count': low_stock_count,
            'search_query': self.request.GET.get('q', '').strip(),
            'selected_branch': self.request.GET.get('branch', '').strip(),
            'selected_category': self.request.GET.get('category', '').strip(),
            'low_stock_filter': self.request.GET.get('low_stock', '').strip(),
        })
        return context


class WarehouseStockCreateView(LoginRequiredMixin, CreateView):
    model = WarehouseStock
    form_class = WarehouseStockForm
    template_name = 'inventory_supplies/warehouse_stocks.html'

    def form_valid(self, form):
        stock = form.save(commit=False)
        stock.created_by = self.request.user
        stock.updated_by = self.request.user
        stock.save()
        messages.success(self.request, f"Stock record for '{stock.inventory_item.item_code}' at {stock.branch.code} created successfully.")
        return redirect('inventory_supplies:warehouse_stock_list')

    def form_invalid(self, form):
        for field, errs in form.errors.items():
            for err in errs:
                messages.error(self.request, f"{field.replace('_', ' ').capitalize()}: {err}")
        return redirect('inventory_supplies:warehouse_stock_list')


class WarehouseStockUpdateView(LoginRequiredMixin, UpdateView):
    model = WarehouseStock
    form_class = WarehouseStockForm
    template_name = 'inventory_supplies/warehouse_stocks.html'

    def get(self, request, *args, **kwargs):
        if request.GET.get('format') == 'json' or request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.META.get('HTTP_X_REQUESTED_WITH') == 'XMLHttpRequest':
            stock = self.get_object()
            return JsonResponse({
                'id': stock.pk,
                'inventory_item': stock.inventory_item_id,
                'item_code': stock.inventory_item.item_code,
                'item_name': stock.inventory_item.name,
                'branch': stock.branch_id,
                'branch_name': stock.branch.name,
                'quantity_on_hand': str(stock.quantity_on_hand),
                'bin_location': stock.bin_location,
                'last_restock_date': stock.last_restock_date.isoformat() if stock.last_restock_date else '',
            })
        return redirect('inventory_supplies:warehouse_stock_list')

    def form_valid(self, form):
        stock = form.save(commit=False)
        stock.updated_by = self.request.user
        stock.save()
        messages.success(self.request, f"Stock record for '{stock.inventory_item.item_code}' at {stock.branch.code} updated successfully.")
        return redirect('inventory_supplies:warehouse_stock_list')

    def form_invalid(self, form):
        for field, errs in form.errors.items():
            for err in errs:
                messages.error(self.request, f"{field.replace('_', ' ').capitalize()}: {err}")
        return redirect('inventory_supplies:warehouse_stock_list')


class WarehouseStockDeleteView(LoginRequiredMixin, View):
    def post(self, request, pk):
        stock = get_object_or_404(WarehouseStock, pk=pk)
        label = f"{stock.inventory_item.item_code} @ {stock.branch.code}"
        try:
            stock.delete()
            messages.success(request, f"Warehouse stock '{label}' deleted successfully.")
        except ProtectedError:
            messages.error(request, f"Cannot delete '{label}' because it is linked to audit records.")
        return redirect('inventory_supplies:warehouse_stock_list')


# ==============================================================================
# Stock Movement Audit Ledger Views
# ==============================================================================

class StockMovementListView(LoginRequiredMixin, ListView):
    model = StockMovement
    template_name = 'inventory_supplies/stock_movements.html'
    context_object_name = 'movements'
    paginate_by = 30

    def get_queryset(self):
        qs = StockMovement.objects.select_related(
            'inventory_item__category',
            'source_branch',
            'destination_branch',
            'created_by'
        )
        q = self.request.GET.get('q', '').strip()
        m_type = self.request.GET.get('type', '').strip()
        branch_id = self.request.GET.get('branch', '').strip()

        if q:
            qs = qs.filter(
                Q(reference_number__icontains=q) |
                Q(inventory_item__item_code__icontains=q) |
                Q(inventory_item__name__icontains=q) |
                Q(notes__icontains=q)
            )
        if m_type:
            qs = qs.filter(movement_type=m_type)
        if branch_id:
            qs = qs.filter(Q(source_branch_id=branch_id) | Q(destination_branch_id=branch_id))

        return qs.order_by('-movement_date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_mov = StockMovement.objects.all()

        context.update({
            'branches': Branch.objects.filter(is_active=True).order_by('name'),
            'movement_types': StockMovement.MovementType.choices,
            'total_movements': all_mov.count(),
            'stock_in_count': all_mov.filter(movement_type=StockMovement.MovementType.STOCK_IN).count(),
            'stock_out_count': all_mov.filter(movement_type=StockMovement.MovementType.STOCK_OUT).count(),
            'transfers_count': all_mov.filter(movement_type=StockMovement.MovementType.TRANSFER).count(),
            'adjustments_count': all_mov.filter(movement_type=StockMovement.MovementType.ADJUSTMENT).count(),
            'total_units_moved': all_mov.aggregate(total=Sum('quantity'))['total'] or Decimal('0.00'),
            'search_query': self.request.GET.get('q', '').strip(),
            'selected_type': self.request.GET.get('type', '').strip(),
            'selected_branch': self.request.GET.get('branch', '').strip(),
        })
        return context




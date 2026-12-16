"""
Forms for Inventory Supplies and Store Management.
Provides styled ModelForms with validation, unique SKU and branch stock checks.
"""
from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import Branch
from .models import ItemCategory, InventoryItem, WarehouseStock, StockMovement

BASE_INPUT_CLASSES = (
    "w-full px-3.5 py-2 text-xs font-semibold text-slate-800 bg-white "
    "border border-slate-200 rounded-xl focus:outline-none focus:ring-2 "
    "focus:ring-oil-500/20 focus:border-oil-500 placeholder-slate-400 transition-all"
)

BASE_SELECT_CLASSES = (
    "w-full px-3.5 py-2 text-xs font-semibold text-slate-800 bg-white "
    "border border-slate-200 rounded-xl focus:outline-none focus:ring-2 "
    "focus:ring-oil-500/20 focus:border-oil-500 transition-all cursor-pointer"
)

BASE_TEXTAREA_CLASSES = (
    "w-full px-3.5 py-2 text-xs font-medium text-slate-800 bg-white "
    "border border-slate-200 rounded-xl focus:outline-none focus:ring-2 "
    "focus:ring-oil-500/20 focus:border-oil-500 placeholder-slate-400 transition-all"
)


class InventoryItemForm(forms.ModelForm):
    """
    Form for adding and editing Inventory Items in the catalog.
    """
    class Meta:
        model = InventoryItem
        fields = [
            'item_code',
            'name',
            'category',
            'part_number',
            'manufacturer',
            'unit_of_measure',
            'minimum_reorder_level',
            'unit_cost',
            'currency',
            'is_active',
            'description',
        ]
        widgets = {
            'item_code': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. WH-VLV-10K-01',
            }),
            'name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 2-1/16" 10K Gate Valve Assembly',
            }),
            'category': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'part_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. CAM-20419-A',
            }),
            'manufacturer': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Cameron / NOV / FMC',
            }),
            'unit_of_measure': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'minimum_reorder_level': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'min': '0',
            }),
            'unit_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'min': '0',
            }),
            'currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'description': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Technical specifications, thread type, pressure rating, or maintenance notes...',
            }),
        }

    def clean_item_code(self):
        code = self.cleaned_data.get('item_code', '').strip().upper()
        if not code:
            raise ValidationError("Item code / SKU is required.")
        qs = InventoryItem.objects.filter(item_code__iexact=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"An inventory item with code '{code}' already exists.")
        return code

    def clean_unit_cost(self):
        cost = self.cleaned_data.get('unit_cost')
        if cost is not None and cost < Decimal('0.00'):
            raise ValidationError("Unit cost cannot be negative.")
        return cost

    def clean_minimum_reorder_level(self):
        reorder = self.cleaned_data.get('minimum_reorder_level')
        if reorder is not None and reorder < Decimal('0.00'):
            raise ValidationError("Minimum reorder level cannot be negative.")
        return reorder


class WarehouseStockForm(forms.ModelForm):
    """
    Form for registering and adjusting physical warehouse stocks per yard/branch.
    """
    class Meta:
        model = WarehouseStock
        fields = [
            'inventory_item',
            'branch',
            'quantity_on_hand',
            'bin_location',
            'last_restock_date',
        ]
        widgets = {
            'inventory_item': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'branch': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'quantity_on_hand': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'min': '0',
                'placeholder': '0.00',
            }),
            'bin_location': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Rack B-04 / Bay 2, Shelf 3',
            }),
            'last_restock_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
        }

    def clean_quantity_on_hand(self):
        qty = self.cleaned_data.get('quantity_on_hand')
        if qty is not None and qty < Decimal('0.00'):
            raise ValidationError("Quantity on hand cannot be negative.")
        return qty

    def clean(self):
        cleaned_data = super().clean()
        item = cleaned_data.get('inventory_item')
        branch = cleaned_data.get('branch')
        if item and branch:
            qs = WarehouseStock.objects.filter(inventory_item=item, branch=branch)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(
                    f"A stock record for item '{item.item_code}' already exists at {branch.name}. "
                    "Please edit the existing record or record a Stock Movement."
                )
        return cleaned_data


class StockMovementForm(forms.ModelForm):
    """
    Form for posting single stock movements with ledger validation.
    """
    class Meta:
        model = StockMovement
        fields = [
            'movement_type',
            'inventory_item',
            'source_branch',
            'destination_branch',
            'quantity',
            'reference_number',
            'movement_date',
            'notes',
        ]
        widgets = {
            'movement_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'inventory_item': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'source_branch': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'destination_branch': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'quantity': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'min': '0.01',
                'placeholder': '1.00',
            }),
            'reference_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. PO-2026-081 or TRF-2026-003',
            }),
            'movement_date': forms.DateTimeInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'datetime-local',
            }),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 2,
                'placeholder': 'Reason for movement, recipient rig, carrier plate, etc.',
            }),
        }

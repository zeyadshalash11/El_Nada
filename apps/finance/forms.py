"""
Frontend ModelForms for Financial Management & Service Streams.
Provides styled inputs with Al Nada brand palette, custom validation,
and operational business logic across all 8 service streams:
1. Equipment Rental Invoicing (BackToBackDeal - deal_type='EQUIPMENT_SUBLEASE')
2. Manpower Supply Billing (TimesheetEntry)
3. Transport by Trip Billing (TripTicket - fixed trip vouchers)
4. Liquid Hauling by KM Billing (TripTicket - tanker odometer / distance KM)
5. Site Maintenance Billing (BackToBackDeal / service packages)
6. Spare Parts Drop-Ship Supply (PassThroughSupply)
7. Client Invoicing & Receivables (ClientInvoice + InvoiceLineItem)
8. Supplier Payables (SupplierBill + SupplierBillLineItem)
"""
from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError

from apps.core.forms import (
    BASE_INPUT_CLASSES,
    BASE_SELECT_CLASSES,
    BASE_TEXTAREA_CLASSES,
    BASE_CHECKBOX_CLASSES,
)
from apps.finance.models import (
    Client,
    Project,
    Site,
    Supplier,
    ClientInvoice,
    InvoiceLineItem,
    SupplierBill,
    SupplierBillLineItem,
    TimesheetEntry,
    TripTicket,
    BackToBackDeal,
    PassThroughSupply,
    SiteCustodyFloat,
    CustodyLiquidation,
    CustodyExpenseLine,
)
from apps.inventory_supplies.models import InventoryItem
from apps.logistics_freight.models import DispatchManifest


# ==============================================================================
# 1. Equipment Rental Invoicing Form (Stream 1)
# ==============================================================================

class EquipmentRentalDealForm(forms.ModelForm):
    """
    Form for equipment day-rate rental invoicing and back-to-back sublease margin pairing.
    Pairs client day-rate revenues with third-party supplier sublease costs.
    """
    class Meta:
        model = BackToBackDeal
        fields = [
            'deal_number',
            'title',
            'client',
            'supplier',
            'project',
            'site',
            'client_revenue',
            'supplier_cost',
            'currency',
            'exchange_rate',
            'status',
            'notes',
        ]
        widgets = {
            'deal_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. RNT-2026-GUPCO-01',
            }),
            'title': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 5" S-135 Drill Pipe 100-Joint Spread Sublease',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'supplier': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'client_revenue': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'supplier_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'exchange_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.0001',
                'placeholder': '50.00',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Rental days, day-rate breakdown, mob/demob fees, inspection certs...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].required = False
        self.fields['site'].required = False
        self.fields['exchange_rate'].required = False
        self.fields['notes'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['supplier'].queryset = Supplier.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')

    def clean_exchange_rate(self):
        rate = self.cleaned_data.get('exchange_rate')
        if rate is not None and rate <= Decimal('0.00'):
            raise ValidationError("Dollar exchange rate must be greater than zero.")
        return rate or Decimal('50.0000')

    def clean_deal_number(self):
        number = self.cleaned_data.get('deal_number', '').strip().upper()
        if not number:
            raise ValidationError("Deal reference number is required.")
        qs = BackToBackDeal.objects.filter(deal_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"A deal with reference '{number}' already exists.")
        return number

    def clean_client_revenue(self):
        rev = self.cleaned_data.get('client_revenue')
        if rev is not None and rev < Decimal('0.00'):
            raise ValidationError("Client revenue cannot be negative.")
        return rev

    def clean_supplier_cost(self):
        cost = self.cleaned_data.get('supplier_cost')
        if cost is not None and cost < Decimal('0.00'):
            raise ValidationError("Supplier cost cannot be negative.")
        return cost

    def clean(self):
        cleaned_data = super().clean()
        # Enforce equipment rental sublease deal type
        self.instance.deal_type = 'EQUIPMENT_SUBLEASE'
        return cleaned_data


# ==============================================================================
# 2. Manpower Supply Billing Form (Stream 2)
# ==============================================================================

class ManpowerTimesheetForm(forms.ModelForm):
    """
    Form for certified crew timesheet entries with regular and 1.5x overtime billing.
    Enforces maximum 24-hour shift limit and locking when billed.
    """
    class Meta:
        model = TimesheetEntry
        fields = [
            'entry_number',
            'employee_name',
            'role_title',
            'date',
            'client',
            'project',
            'site',
            'hours_regular',
            'hours_overtime',
            'day_rate',
            'hourly_rate',
            'is_billed',
            'invoice',
        ]
        widgets = {
            'entry_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. TS-2026-GUPCO-014',
            }),
            'employee_name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Eng. Mahmoud Abdel-Aziz',
            }),
            'role_title': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Senior Directional Driller',
            }),
            'date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'hours_regular': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.25',
                'min': '0.00',
                'max': '24.00',
                'placeholder': '8.00',
            }),
            'hours_overtime': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.25',
                'min': '0.00',
                'max': '24.00',
                'placeholder': '0.00',
            }),
            'day_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'hourly_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'is_billed': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
            'invoice': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['invoice'].required = False
        self.fields['is_billed'].required = False
        self.fields['day_rate'].required = False
        self.fields['hourly_rate'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')
        self.fields['invoice'].queryset = ClientInvoice.objects.all().order_by('-issue_date')

    def clean_entry_number(self):
        number = self.cleaned_data.get('entry_number', '').strip().upper()
        if not number:
            raise ValidationError("Timesheet entry number is required.")
        qs = TimesheetEntry.objects.filter(entry_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Timesheet entry '{number}' already exists.")
        return number

    def clean_hours_regular(self):
        val = self.cleaned_data.get('hours_regular')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Regular hours cannot be negative.")
        return val

    def clean_hours_overtime(self):
        val = self.cleaned_data.get('hours_overtime')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Overtime hours cannot be negative.")
        return val

    def clean(self):
        cleaned_data = super().clean()
        # Protect billed timesheets from modification
        if self.instance.pk and self.instance.is_billed:
            if not self.instance.invoice or cleaned_data.get('is_billed'):
                inv_num = self.instance.invoice.invoice_number if self.instance.invoice else "Client Invoice"
                raise ValidationError(
                    f"This timesheet has already been billed under invoice '{inv_num}' and is locked against modifications."
                )

        # 24-Hour Daily Shift Limit
        h_reg = cleaned_data.get('hours_regular') or Decimal('0.00')
        h_ot = cleaned_data.get('hours_overtime') or Decimal('0.00')
        if (h_reg + h_ot) > Decimal('24.00'):
            raise ValidationError("Total daily logged hours (regular + overtime) cannot exceed 24.00 hours per day.")

        # Rate requirement
        day_rt = cleaned_data.get('day_rate') or Decimal('0.00')
        hr_rt = cleaned_data.get('hourly_rate') or Decimal('0.00')
        if day_rt <= Decimal('0.00') and hr_rt <= Decimal('0.00'):
            raise ValidationError("Must provide either a Day Rate or an Hourly Rate for timesheet billing.")

        # Overtime requires hourly rate
        if h_ot > Decimal('0.00') and hr_rt <= Decimal('0.00'):
            self.add_error('hourly_rate', "Overtime billing requires an hourly rate to compute the 1.5x multiplier.")

        return cleaned_data


# ==============================================================================
# 3. Transport by Trip Billing Form (Stream 3)
# ==============================================================================

class TripTransportForm(forms.ModelForm):
    """
    Form for fixed trip voucher (بونات النقل) hauling: casing, tubulars, heavy rig equipment.
    Governed by flat tariff per trip.
    """
    class Meta:
        model = TripTicket
        fields = [
            'ticket_number',
            'client',
            'project',
            'site',
            'origin',
            'destination',
            'departure_date',
            'arrival_date',
            'cargo_type',
            'truck_plate',
            'driver_name',
            'base_trip_charge',
            'dispatch_manifest',
            'is_billed',
        ]
        widgets = {
            'ticket_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. BON-2026-104',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'origin': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Cairo Free Zone Logistics Yard',
            }),
            'destination': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Rig EDC-54, Morgan Concession',
            }),
            'departure_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'arrival_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'cargo_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'truck_plate': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. ط ص ع 4821 / EGY-TRK-102',
            }),
            'driver_name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Ahmed Mahmoud',
            }),
            'base_trip_charge': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'dispatch_manifest': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'is_billed': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['arrival_date'].required = False
        self.fields['dispatch_manifest'].required = False
        self.fields['is_billed'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')
        self.fields['dispatch_manifest'].queryset = DispatchManifest.objects.all().order_by('-departure_time')

    def clean_ticket_number(self):
        number = self.cleaned_data.get('ticket_number', '').strip().upper()
        if not number:
            raise ValidationError("Trip voucher number is required.")
        qs = TripTicket.objects.filter(ticket_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Trip voucher '{number}' already exists.")
        return number

    def clean_base_trip_charge(self):
        charge = self.cleaned_data.get('base_trip_charge')
        if charge is not None and charge <= Decimal('0.00'):
            raise ValidationError("Fixed trip voucher charge must be positive.")
        return charge

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk and self.instance.is_billed:
            raise ValidationError("This trip ticket has already been billed and is locked against modifications.")

        dep = cleaned_data.get('departure_date')
        arr = cleaned_data.get('arrival_date')
        if dep and arr and arr < dep:
            self.add_error('arrival_date', "Arrival date cannot be prior to departure date.")

        # Enforce fixed trip semantics: zero out distance & rate_per_km
        self.instance.distance_km = Decimal('0.00')
        self.instance.rate_per_km = Decimal('0.00')
        self.instance.start_odometer_km = Decimal('0.00')
        self.instance.end_odometer_km = Decimal('0.00')
        return cleaned_data


# ==============================================================================
# 4. Liquid Hauling by KM Billing Form (Stream 4)
# ==============================================================================

class LiquidHaulingForm(forms.ModelForm):
    """
    Form for bulk liquid transport: crude oil, drilling water, and camp potable water.
    Billed per-kilometer based on departure and arrival odometer readings.
    """
    LIQUID_CARGO_CHOICES = [
        ('CRUDE_OIL', 'Crude Oil Hauling'),
        ('DRILLING_WATER', 'Drilling Water Hauling'),
        ('POTABLE_WATER', 'Potable Camp Water'),
    ]

    class Meta:
        model = TripTicket
        fields = [
            'ticket_number',
            'client',
            'project',
            'site',
            'origin',
            'destination',
            'departure_date',
            'arrival_date',
            'cargo_type',
            'truck_plate',
            'driver_name',
            'start_odometer_km',
            'end_odometer_km',
            'distance_km',
            'rate_per_km',
            'base_trip_charge',
            'dispatch_manifest',
            'is_billed',
        ]
        widgets = {
            'ticket_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. LIQ-2026-089',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'origin': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Suez Water Desalination Terminal',
            }),
            'destination': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Rig EDC-54, Morgan Concession',
            }),
            'departure_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'arrival_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'cargo_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'truck_plate': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. TNK-54 / EGY-9182',
            }),
            'driver_name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Tarek Mansour',
            }),
            'start_odometer_km': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.1',
                'placeholder': '124500.0',
            }),
            'end_odometer_km': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.1',
                'placeholder': '125120.0',
            }),
            'distance_km': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.1',
                'placeholder': '620.0',
            }),
            'rate_per_km': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '2.50',
            }),
            'base_trip_charge': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'dispatch_manifest': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'is_billed': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['arrival_date'].required = False
        self.fields['distance_km'].required = False
        self.fields['base_trip_charge'].required = False
        self.fields['dispatch_manifest'].required = False
        self.fields['is_billed'].required = False
        self.fields['cargo_type'].choices = self.LIQUID_CARGO_CHOICES
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')
        self.fields['dispatch_manifest'].queryset = DispatchManifest.objects.all().order_by('-departure_time')

    def clean_ticket_number(self):
        number = self.cleaned_data.get('ticket_number', '').strip().upper()
        if not number:
            raise ValidationError("Liquid hauling ticket number is required.")
        qs = TripTicket.objects.filter(ticket_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Tanker ticket '{number}' already exists.")
        return number

    def clean_start_odometer_km(self):
        val = self.cleaned_data.get('start_odometer_km')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Start odometer reading cannot be negative.")
        return val

    def clean_end_odometer_km(self):
        val = self.cleaned_data.get('end_odometer_km')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("End odometer reading cannot be negative.")
        return val

    def clean_rate_per_km(self):
        val = self.cleaned_data.get('rate_per_km')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Rate per KM cannot be negative.")
        return val

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk and self.instance.is_billed:
            raise ValidationError("This tanker ticket has already been billed and is locked against modifications.")

        dep = cleaned_data.get('departure_date')
        arr = cleaned_data.get('arrival_date')
        if dep and arr and arr < dep:
            self.add_error('arrival_date', "Arrival date cannot be prior to departure date.")

        start_odo = cleaned_data.get('start_odometer_km')
        end_odo = cleaned_data.get('end_odometer_km')
        dist = cleaned_data.get('distance_km')

        if start_odo is not None and end_odo is not None:
            if end_odo < start_odo:
                self.add_error(
                    'end_odometer_km',
                    f"End odometer ({end_odo}) cannot be less than start odometer ({start_odo})."
                )
            elif end_odo > start_odo and (not dist or dist == Decimal('0.00')):
                dist = end_odo - start_odo
                cleaned_data['distance_km'] = dist
                self.instance.distance_km = dist

        if not dist or dist <= Decimal('0.00'):
            self.add_error('distance_km', "Calculated distance must be greater than 0 KM.")

        rate = cleaned_data.get('rate_per_km')
        base = cleaned_data.get('base_trip_charge')
        if (not rate or rate <= Decimal('0.00')) and (not base or base <= Decimal('0.00')):
            raise ValidationError("Liquid hauling requires either a positive Rate per KM or a Base Call-Out Fee.")

        return cleaned_data


# ==============================================================================
# 5. Site Maintenance Billing Form (Stream 5)
# ==============================================================================

class SiteMaintenanceForm(forms.ModelForm):
    """
    Form for rig site maintenance, overhaul packages, and technical servicing.
    Pairs packaged client revenue with technician/subcontractor costs.
    """
    class Meta:
        model = BackToBackDeal
        fields = [
            'deal_number',
            'title',
            'client',
            'supplier',
            'project',
            'site',
            'client_revenue',
            'supplier_cost',
            'currency',
            'exchange_rate',
            'status',
            'notes',
        ]
        widgets = {
            'deal_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. MNT-2026-052',
            }),
            'title': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Rig Power Generation 250hr Overhaul Service Package',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'supplier': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'client_revenue': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'supplier_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'exchange_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.0001',
                'placeholder': '50.00',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Package scope, work order findings, technician sign-off, replacement parts...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].required = False
        self.fields['site'].required = False
        self.fields['exchange_rate'].required = False
        self.fields['notes'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['supplier'].queryset = Supplier.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')

    def clean_exchange_rate(self):
        rate = self.cleaned_data.get('exchange_rate')
        if rate is not None and rate <= Decimal('0.00'):
            raise ValidationError("Dollar exchange rate must be greater than zero.")
        return rate or Decimal('50.0000')

    def clean_deal_number(self):
        number = self.cleaned_data.get('deal_number', '').strip().upper()
        if not number:
            raise ValidationError("Maintenance service order number is required.")
        qs = BackToBackDeal.objects.filter(deal_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"A service package with order '{number}' already exists.")
        return number

    def clean_client_revenue(self):
        rev = self.cleaned_data.get('client_revenue')
        if rev is not None and rev < Decimal('0.00'):
            raise ValidationError("Client package revenue cannot be negative.")
        return rev

    def clean_supplier_cost(self):
        cost = self.cleaned_data.get('supplier_cost')
        if cost is not None and cost < Decimal('0.00'):
            raise ValidationError("Subcontractor / technical cost cannot be negative.")
        return cost

    def clean(self):
        cleaned_data = super().clean()
        if not self.instance.deal_type:
            self.instance.deal_type = 'EQUIPMENT_SUBLEASE'
        return cleaned_data


# ==============================================================================
# 6. Spare Parts Drop-Ship Supply Form (Stream 6)
# ==============================================================================

class PassThroughSupplyForm(forms.ModelForm):
    """
    Form for direct pass-through drop-ship supply transactions.
    Directly pairs supplier purchase cost with client sales billing price.
    INVARIANT RULE: Never touches WarehouseStock and never creates StockMovement.
    """
    class Meta:
        model = PassThroughSupply
        fields = [
            'transaction_number',
            'supplier',
            'client',
            'project',
            'site',
            'inventory_item',
            'item_description',
            'quantity',
            'unit_of_measure',
            'supplier_unit_cost',
            'supplier_total_cost',
            'client_unit_price',
            'client_total_price',
            'supplier_po_reference',
            'client_delivery_ticket',
            'delivery_date',
            'status',
            'notes',
        ]
        widgets = {
            'transaction_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. PTS-2026-004',
            }),
            'supplier': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'inventory_item': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'item_description': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 5-1/2" Casing Float Collar & Guide Shoe Assembly',
            }),
            'quantity': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '1.00',
            }),
            'unit_of_measure': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'PIECE, SET, METER, KIT',
            }),
            'supplier_unit_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'supplier_total_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'client_unit_price': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'client_total_price': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'supplier_po_reference': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. PO-2026-VAL-09',
            }),
            'client_delivery_ticket': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. RDN-GUPCO-881',
            }),
            'delivery_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Mill test certificates, heat numbers, direct transit details...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['inventory_item'].required = False
        self.fields['supplier_po_reference'].required = False
        self.fields['client_delivery_ticket'].required = False
        self.fields['notes'].required = False
        self.fields['supplier_total_cost'].required = False
        self.fields['client_total_price'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['supplier'].queryset = Supplier.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')
        self.fields['inventory_item'].queryset = InventoryItem.objects.all().order_by('name')

    def clean_transaction_number(self):
        number = self.cleaned_data.get('transaction_number', '').strip().upper()
        if not number:
            raise ValidationError("Transaction number is required.")
        qs = PassThroughSupply.objects.filter(transaction_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Drop-ship transaction '{number}' already exists.")
        return number

    def clean_quantity(self):
        qty = self.cleaned_data.get('quantity')
        if qty is not None and qty <= Decimal('0.00'):
            raise ValidationError("Quantity must be greater than zero.")
        return qty

    def clean_supplier_unit_cost(self):
        val = self.cleaned_data.get('supplier_unit_cost')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Supplier unit cost cannot be negative.")
        return val

    def clean_client_unit_price(self):
        val = self.cleaned_data.get('client_unit_price')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Client unit price cannot be negative.")
        return val

    def clean(self):
        cleaned_data = super().clean()
        if self.instance.pk and self.instance.status == 'BILLED_TO_CLIENT':
            raise ValidationError("This drop-ship supply transaction has already been billed to the client and cannot be altered.")

        qty = cleaned_data.get('quantity') or Decimal('0.00')
        supp_cost = cleaned_data.get('supplier_unit_cost') or Decimal('0.00')
        client_price = cleaned_data.get('client_unit_price') or Decimal('0.00')

        if qty > Decimal('0.00'):
            supp_tot = (qty * supp_cost).quantize(Decimal('0.01'))
            client_tot = (qty * client_price).quantize(Decimal('0.01'))
            cleaned_data['supplier_total_cost'] = supp_tot
            cleaned_data['client_total_price'] = client_tot
            self.instance.supplier_total_cost = supp_tot
            self.instance.client_total_price = client_tot

        return cleaned_data


# ==============================================================================
# 7. Client Invoicing & Receivables Form (Stream 7)
# ==============================================================================

class ClientInvoiceForm(forms.ModelForm):
    """
    Form for formal client tax invoices and accounts receivable tracking.
    Enforces due date chronological order and auto-calculates tax and net total.
    """
    class Meta:
        model = ClientInvoice
        fields = [
            'invoice_number',
            'client',
            'project',
            'site',
            'issue_date',
            'due_date',
            'currency',
            'exchange_rate',
            'subtotal',
            'tax_rate_percent',
            'tax_amount',
            'discount_amount',
            'total_amount',
            'status',
            'notes',
        ]
        widgets = {
            'invoice_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. INV-2026-001',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'issue_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'due_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'exchange_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.0001',
                'min': '0.0001',
                'placeholder': '50.0000',
            }),
            'subtotal': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'tax_rate_percent': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'tax_amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'discount_amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'total_amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Bank wire details, IBAN, Free Zone tax exemption reference, commercial terms...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].required = False
        self.fields['site'].required = False
        self.fields['notes'].required = False
        self.fields['tax_amount'].required = False
        self.fields['total_amount'].required = False
        self.fields['discount_amount'].required = False
        self.fields['exchange_rate'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')
        self.fields['site'].queryset = Site.objects.all().order_by('name')

    def clean_exchange_rate(self):
        rate = self.cleaned_data.get('exchange_rate')
        if rate is not None and rate <= Decimal('0.00'):
            raise ValidationError("Dollar exchange rate must be greater than zero.")
        return rate or Decimal('50.0000')

    def clean_invoice_number(self):
        number = self.cleaned_data.get('invoice_number', '').strip().upper()
        if not number:
            raise ValidationError("Invoice number is required.")
        qs = ClientInvoice.objects.filter(invoice_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Invoice '{number}' already exists.")
        return number

    def clean_subtotal(self):
        val = self.cleaned_data.get('subtotal')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Invoice subtotal cannot be negative.")
        return val

    def clean_tax_rate_percent(self):
        val = self.cleaned_data.get('tax_rate_percent')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Tax rate percentage cannot be negative.")
        return val

    def clean_discount_amount(self):
        val = self.cleaned_data.get('discount_amount')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Discount amount cannot be negative.")
        return val

    def clean(self):
        cleaned_data = super().clean()
        issue = cleaned_data.get('issue_date')
        due = cleaned_data.get('due_date')
        if issue and due and due < issue:
            self.add_error('due_date', "Invoice payment due date cannot precede the issue date.")

        subtotal = cleaned_data.get('subtotal') or Decimal('0.00')
        tax_pct = cleaned_data.get('tax_rate_percent') or Decimal('0.00')
        tax_amt = (subtotal * (tax_pct / Decimal('100.00'))).quantize(Decimal('0.01'))
        discount = cleaned_data.get('discount_amount') or Decimal('0.00')

        if discount > (subtotal + tax_amt):
            self.add_error('discount_amount', "Discount amount cannot exceed invoice subtotal plus tax.")

        total = max(Decimal('0.00'), subtotal + tax_amt - discount)
        cleaned_data['tax_amount'] = tax_amt
        cleaned_data['total_amount'] = total
        self.instance.tax_amount = tax_amt
        self.instance.total_amount = total

        return cleaned_data


# ==============================================================================
# 8. Supplier Payables Form (Stream 8)
# ==============================================================================

class SupplierBillForm(forms.ModelForm):
    """
    Form for vendor accounts payable (AP) vouchers and supplier bills.
    Enforces due date chronological order and auto-computes total payable liability.
    """
    class Meta:
        model = SupplierBill
        fields = [
            'bill_number',
            'supplier',
            'project',
            'reference_po',
            'bill_date',
            'due_date',
            'currency',
            'exchange_rate',
            'subtotal',
            'tax_amount',
            'total_amount',
            'status',
            'notes',
        ]
        widgets = {
            'bill_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. BIL-2026-055',
            }),
            'supplier': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'reference_po': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. PO-2026-VAL-09',
            }),
            'bill_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'due_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'exchange_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.0001',
                'min': '0.0001',
                'placeholder': '50.0000',
            }),
            'subtotal': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'tax_amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'total_amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Vendor payment terms, bank transfer voucher, remittance notes...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].required = False
        self.fields['reference_po'].required = False
        self.fields['tax_amount'].required = False
        self.fields['total_amount'].required = False
        self.fields['notes'].required = False
        self.fields['exchange_rate'].required = False
        self.fields['supplier'].queryset = Supplier.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')

    def clean_exchange_rate(self):
        rate = self.cleaned_data.get('exchange_rate')
        if rate is not None and rate <= Decimal('0.00'):
            raise ValidationError("Dollar exchange rate must be greater than zero.")
        return rate or Decimal('50.0000')

    def clean_bill_number(self):
        number = self.cleaned_data.get('bill_number', '').strip().upper()
        if not number:
            raise ValidationError("Supplier bill number is required.")
        qs = SupplierBill.objects.filter(bill_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Supplier bill '{number}' already exists.")
        return number

    def clean_subtotal(self):
        val = self.cleaned_data.get('subtotal')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Bill subtotal cannot be negative.")
        return val

    def clean_tax_amount(self):
        val = self.cleaned_data.get('tax_amount')
        if val is not None and val < Decimal('0.00'):
            raise ValidationError("Tax amount cannot be negative.")
        return val

    def clean(self):
        cleaned_data = super().clean()
        b_date = cleaned_data.get('bill_date')
        d_date = cleaned_data.get('due_date')
        if b_date and d_date and d_date < b_date:
            self.add_error('due_date', "Payment due date cannot precede the bill date.")

        subtotal = cleaned_data.get('subtotal') or Decimal('0.00')
        tax = cleaned_data.get('tax_amount') or Decimal('0.00')
        total = subtotal + tax
        cleaned_data['total_amount'] = total
        self.instance.total_amount = total

        return cleaned_data


# ==============================================================================
# Supplementary Line Item & Custody Liquidation Forms
# ==============================================================================

class InvoiceLineItemForm(forms.ModelForm):
    """
    Form for itemized commercial line items on client invoices across all streams.
    """
    class Meta:
        model = InvoiceLineItem
        fields = [
            'invoice',
            'line_type',
            'description',
            'quantity',
            'unit_of_measure',
            'unit_price',
            'total_price',
            'operational_reference',
        ]
        widgets = {
            'invoice': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'line_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'description': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 5" Drill Pipe Rental (14 Days) / Wellsite Directional Drilling',
            }),
            'quantity': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '1.00',
            }),
            'unit_of_measure': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'DAY, HRS, KM, TRIP, EACH',
            }),
            'unit_price': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'total_price': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'operational_reference': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'Originating ticket # / contract #',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['operational_reference'].required = False
        self.fields['total_price'].required = False
        if 'invoice' in self.fields:
            self.fields['invoice'].required = False

    def clean(self):
        cleaned_data = super().clean()
        qty = cleaned_data.get('quantity') or Decimal('0.00')
        price = cleaned_data.get('unit_price') or Decimal('0.00')
        total = (qty * price).quantize(Decimal('0.01'))
        cleaned_data['total_price'] = total
        self.instance.total_price = total
        return cleaned_data


class SupplierBillLineItemForm(forms.ModelForm):
    """
    Form for line-item expense details on supplier AP bills.
    """
    class Meta:
        model = SupplierBillLineItem
        fields = [
            'bill',
            'expense_category',
            'description',
            'quantity',
            'unit_cost',
            'total_cost',
        ]
        widgets = {
            'bill': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'expense_category': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'description': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Subcontracted Tool Hire / Carrier Transit Fee',
            }),
            'quantity': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '1.00',
            }),
            'unit_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'total_cost': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['total_cost'].required = False
        if 'bill' in self.fields:
            self.fields['bill'].required = False

    def clean(self):
        cleaned_data = super().clean()
        qty = cleaned_data.get('quantity') or Decimal('0.00')
        cost = cleaned_data.get('unit_cost') or Decimal('0.00')
        total = (qty * cost).quantize(Decimal('0.01'))
        cleaned_data['total_cost'] = total
        self.instance.total_cost = total
        return cleaned_data


class SiteCustodyFloatForm(forms.ModelForm):
    """
    Form for field petty cash advances issued to wellsite custodians.
    """
    class Meta:
        model = SiteCustodyFloat
        fields = [
            'float_number',
            'custodian',
            'project',
            'site',
            'advance_amount',
            'advance_date',
            'currency',
            'status',
            'notes',
        ]
        widgets = {
            'float_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. CST-2026-015',
            }),
            'custodian': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'site': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'advance_amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '10000.00',
            }),
            'advance_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Rig emergency operational advance purpose...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].required = False
        self.fields['site'].required = False
        self.fields['notes'].required = False

    def clean_advance_amount(self):
        val = self.cleaned_data.get('advance_amount')
        if val is not None and val <= Decimal('0.00'):
            raise ValidationError("Advance amount must be strictly positive.")
        return val


class CustodyLiquidationForm(forms.ModelForm):
    """
    Form for site engineer cash float liquidation reconciliation.
    """
    class Meta:
        model = CustodyLiquidation
        fields = [
            'liquidation_number',
            'custody_float',
            'liquidation_date',
            'status',
            'notes',
        ]
        widgets = {
            'liquidation_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. LIQ-2026-088',
            }),
            'custody_float': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'liquidation_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Field expense reconciliation notes, settlement balance details...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['notes'].required = False


class CustodyExpenseLineForm(forms.ModelForm):
    """
    Form for individual receipt-backed expenses under a custody liquidation.
    """
    class Meta:
        model = CustodyExpenseLine
        fields = [
            'liquidation',
            'expense_type',
            'expense_category',
            'description',
            'receipt_number',
            'vendor_name',
            'amount',
            'expense_date',
        ]
        widgets = {
            'liquidation': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'expense_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'expense_category': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'description': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Emergency rig generator diesel / desert road toll permits',
            }),
            'receipt_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. REC-8831',
            }),
            'vendor_name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Misr Petroleum Station',
            }),
            'amount': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'expense_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['receipt_number'].required = False
        self.fields['vendor_name'].required = False

    def clean_amount(self):
        val = self.cleaned_data.get('amount')
        if val is not None and val <= Decimal('0.00'):
            raise ValidationError("Expense line amount must be positive.")
        return val

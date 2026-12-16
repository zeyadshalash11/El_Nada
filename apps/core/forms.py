"""
Frontend ModelForms for Operations & Master Data Management.
Provides styled inputs with Al Nada brand palette, custom validation,
and audit trail compatibility.
"""
from decimal import Decimal
from django import forms
from django.core.exceptions import ObjectDoesNotExist, ValidationError

from apps.finance.models import (
    Client,
    ContractSchedule,
    ContractScheduleItem,
    Project,
    Site,
    Supplier,
)
from apps.logistics_freight.models import Driver, Vehicle


# ==============================================================================
# Shared Tailwind Widget Styling Constants (Al Nada Palette)
# ==============================================================================

BASE_INPUT_CLASSES = (
    "w-full px-3.5 py-2 text-xs font-semibold text-slate-800 bg-white "
    "border border-slate-200 rounded-xl focus:outline-none focus:ring-2 "
    "focus:ring-oil-500/20 focus:border-oil-500 placeholder-slate-400 transition-all"
)

BASE_SELECT_CLASSES = (
    "w-full px-3.5 py-2 text-xs font-semibold text-slate-800 bg-white "
    "border border-slate-200 rounded-xl focus:outline-none focus:ring-2 "
    "focus:ring-oil-500/20 focus:border-oil-500 transition-all"
)

BASE_TEXTAREA_CLASSES = (
    "w-full px-3.5 py-2 text-xs font-normal text-slate-800 bg-white "
    "border border-slate-200 rounded-xl focus:outline-none focus:ring-2 "
    "focus:ring-oil-500/20 focus:border-oil-500 placeholder-slate-400 transition-all"
)

BASE_CHECKBOX_CLASSES = (
    "w-4 h-4 rounded border-slate-300 text-oil-800 focus:ring-oil-800 transition-all cursor-pointer"
)


# ==============================================================================
# 1. Contract & Scope Forms
# ==============================================================================

class ContractScheduleForm(forms.ModelForm):
    """
    Form for creating and editing Client Master Contract Schedules.
    """
    class Meta:
        model = ContractSchedule
        fields = [
            'schedule_number',
            'contract_reference',
            'client',
            'project',
            'title',
            'start_date',
            'end_date',
            'ceiling_budget_usd',
            'is_active',
        ]
        widgets = {
            'schedule_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. SCH-2026-GUPCO-01',
            }),
            'contract_reference': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. AGR-GUPCO-MORGAN-004',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'title': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Authorized Downhole Tools & Flowline Rate Schedule',
            }),
            'start_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'end_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'ceiling_budget_usd': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'is_active': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['project'].required = False
        self.fields['ceiling_budget_usd'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')

    def clean_schedule_number(self):
        number = self.cleaned_data.get('schedule_number', '').strip().upper()
        if not number:
            raise ValidationError("Schedule number is required.")
        qs = ContractSchedule.objects.filter(schedule_number__iexact=number)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Contract schedule '{number}' already exists.")
        return number

    def clean_ceiling_budget_usd(self):
        val = self.cleaned_data.get('ceiling_budget_usd')
        if val is not None and val < 0:
            raise ValidationError("Ceiling budget cannot be negative.")
        return val

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')
        if start and end and start > end:
            self.add_error('end_date', "Effective end date cannot precede start date.")
        return cleaned_data


class ContractScheduleItemForm(forms.ModelForm):
    """
    Form for line-item rate and quantity authorizations within a contract schedule.
    """
    class Meta:
        model = ContractScheduleItem
        fields = [
            'schedule',
            'item_code',
            'description',
            'service_category',
            'agreed_unit_rate',
            'max_authorized_quantity',
            'consumed_quantity',
            'unit_of_measure',
            'is_active',
        ]
        widgets = {
            'schedule': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'item_code': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. TOOL-DP-500',
            }),
            'description': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 5" Drill Pipe S-135 19.50# Range 2',
            }),
            'service_category': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'agreed_unit_rate': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'max_authorized_quantity': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '100.00',
            }),
            'consumed_quantity': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'unit_of_measure': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. DAY, MTR, HRS, UNIT',
            }),
            'is_active': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, schedule=None, **kwargs):
        self.schedule = schedule
        super().__init__(*args, **kwargs)
        if self.schedule is None and self.instance and hasattr(self.instance, 'schedule_id') and self.instance.schedule_id:
            try:
                self.schedule = self.instance.schedule
            except (ObjectDoesNotExist, AttributeError):
                self.schedule = None
        if self.schedule and hasattr(self.instance, 'schedule_id') and not self.instance.schedule_id:
            self.instance.schedule = self.schedule
        if 'schedule' in self.fields:
            self.fields['schedule'].required = False
            if self.schedule:
                self.fields['schedule'].initial = self.schedule
        self.fields['consumed_quantity'].required = False
        if not self.instance.pk and 'consumed_quantity' not in self.initial:
            self.initial['consumed_quantity'] = Decimal('0.00')

    def clean_item_code(self):
        code = self.cleaned_data.get('item_code', '').strip().upper()
        if not code:
            raise ValidationError("Item code is required.")
        return code

    def clean_agreed_unit_rate(self):
        rate = self.cleaned_data.get('agreed_unit_rate')
        if rate is not None and rate < 0:
            raise ValidationError("Agreed unit rate cannot be negative.")
        return rate

    def clean_max_authorized_quantity(self):
        qty = self.cleaned_data.get('max_authorized_quantity')
        if qty is not None and qty < 0:
            raise ValidationError("Authorized quantity cannot be negative.")
        return qty

    def clean_consumed_quantity(self):
        qty = self.cleaned_data.get('consumed_quantity')
        if qty is None:
            return Decimal('0.00')
        if qty < 0:
            raise ValidationError("Consumed quantity cannot be negative.")
        return qty

    def clean(self):
        cleaned_data = super().clean()
        schedule = (
            cleaned_data.get('schedule')
            or getattr(self, 'schedule', None)
            or getattr(self.instance, 'schedule', None)
        )
        if not schedule and hasattr(self.instance, 'schedule_id') and self.instance.schedule_id:
            try:
                schedule = self.instance.schedule
            except (ObjectDoesNotExist, AttributeError):
                schedule = None
        if schedule:
            cleaned_data['schedule'] = schedule

        item_code = cleaned_data.get('item_code')
        if schedule and item_code:
            qs = ContractScheduleItem.objects.filter(schedule=schedule, item_code__iexact=item_code)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error('item_code', f"Item code '{item_code}' is already registered for this schedule.")
        return cleaned_data


# ==============================================================================
# 2. Supplier & Vendor Form
# ==============================================================================

class SupplierForm(forms.ModelForm):
    """
    Form for registering and managing equipment vendors, carriers, and contractors.
    """
    class Meta:
        model = Supplier
        fields = [
            'code',
            'name',
            'supplier_type',
            'contact_person',
            'email',
            'phone',
            'tax_id',
            'payment_terms_days',
            'is_active',
        ]
        widgets = {
            'code': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. SUP-VAL-01',
            }),
            'name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Vallourec Oil & Gas Tubing Ltd',
            }),
            'supplier_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'contact_person': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Eng. Tarek Mansour',
            }),
            'email': forms.EmailInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'billing@supplier.com',
            }),
            'phone': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': '+20 10 1234 5678',
            }),
            'tax_id': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'Tax ID / VAT Registry',
            }),
            'payment_terms_days': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'min': '0',
                'placeholder': '30',
            }),
            'is_active': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contact_person'].required = False
        self.fields['email'].required = False
        self.fields['phone'].required = False
        self.fields['tax_id'].required = False

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip().upper()
        if not code:
            raise ValidationError("Supplier code is required.")
        qs = Supplier.objects.filter(code__iexact=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Supplier code '{code}' already exists.")
        return code

    def clean_payment_terms_days(self):
        days = self.cleaned_data.get('payment_terms_days')
        if days is not None and days < 0:
            raise ValidationError("Payment terms cannot be negative.")
        return days


# ==============================================================================
# 3. Driver & Fleet Forms
# ==============================================================================

class DriverForm(forms.ModelForm):
    """
    Form for heavy haulage and field transport drivers.
    """
    class Meta:
        model = Driver
        fields = [
            'name',
            'phone',
            'national_id',
            'license_number',
            'carrier_company',
            'is_active',
            'notes',
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'Driver Full Name (e.g. Ahmed Mahmoud)',
            }),
            'phone': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': '+20 10 1234 5678',
            }),
            'national_id': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': '14-digit Egyptian National ID',
            }),
            'license_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'Heavy Transport License #',
            }),
            'carrier_company': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Al Nada Fleet, Nile Transport',
            }),
            'is_active': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Safety clearance, medical notes, oilfield approvals...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone'].required = False
        self.fields['national_id'].required = False
        self.fields['license_number'].required = False
        self.fields['carrier_company'].required = False
        self.fields['notes'].required = False

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise ValidationError("Driver full name is required.")
        return name


class VehicleForm(forms.ModelForm):
    """
    Form for heavy transport trucks, water/crude oil tankers, and mobile equipment.
    """
    class Meta:
        model = Vehicle
        fields = [
            'plate_number',
            'vehicle_type',
            'carrier_company',
            'capacity',
            'assigned_driver',
            'is_active',
            'notes',
        ]
        widgets = {
            'plate_number': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. EGY-7892 or أ ب ج 1234',
            }),
            'vehicle_type': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'carrier_company': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Al Nada Logistics, PetroHaul',
            }),
            'capacity': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 50 Tons, 30 m³, 70 BBL',
            }),
            'assigned_driver': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'is_active': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
            'notes': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Fleet maintenance notes, GPS tracker code, inspection expiry...',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['carrier_company'].required = False
        self.fields['capacity'].required = False
        self.fields['assigned_driver'].required = False
        self.fields['notes'].required = False
        self.fields['assigned_driver'].queryset = Driver.objects.all().order_by('name')

    def clean_plate_number(self):
        plate = self.cleaned_data.get('plate_number', '').strip().upper()
        if not plate:
            raise ValidationError("Plate number is required.")
        qs = Vehicle.objects.filter(plate_number__iexact=plate)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Vehicle with plate '{plate}' already exists.")
        return plate


# ==============================================================================
# 4. Client / Operator Form
# ==============================================================================

class ClientForm(forms.ModelForm):
    """
    Form for oil and gas exploration and production clients.
    """
    class Meta:
        model = Client
        fields = [
            'code',
            'name',
            'contact_person',
            'email',
            'phone',
            'billing_address',
            'tax_id',
            'default_currency',
            'payment_terms_days',
            'is_active',
        ]
        widgets = {
            'code': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. CLI-GUPCO-01',
            }),
            'name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Gulf of Suez Petroleum Company',
            }),
            'contact_person': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Eng. Operations Lead',
            }),
            'email': forms.EmailInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'invoicing@gupco.net',
            }),
            'phone': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': '+20 2 2700 0000',
            }),
            'billing_address': forms.Textarea(attrs={
                'class': BASE_TEXTAREA_CLASSES,
                'rows': 3,
                'placeholder': 'Corporate Headquarters Address, Cairo, Egypt',
            }),
            'tax_id': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'Commercial Registry / Tax Card #',
            }),
            'default_currency': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'payment_terms_days': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'min': '0',
                'placeholder': '30',
            }),
            'is_active': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['contact_person'].required = False
        self.fields['email'].required = False
        self.fields['phone'].required = False
        self.fields['billing_address'].required = False
        self.fields['tax_id'].required = False

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip().upper()
        if not code:
            raise ValidationError("Client code is required.")
        qs = Client.objects.filter(code__iexact=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Client code '{code}' already exists.")
        return code

    def clean_payment_terms_days(self):
        days = self.cleaned_data.get('payment_terms_days')
        if days is not None and days < 0:
            raise ValidationError("Payment terms cannot be negative.")
        return days


# ==============================================================================
# 5. Site / Rig Concession Form
# ==============================================================================

class SiteForm(forms.ModelForm):
    """
    Form for drilling concessions, offshore rigs, wellheads, and yard destinations.
    """
    class Meta:
        model = Site
        fields = [
            'code',
            'name',
            'client',
            'project',
            'region',
            'coordinates',
            'is_offshore',
        ]
        widgets = {
            'code': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. STE-MRG-14',
            }),
            'name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Morgan Marine Platform #14',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'project': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'region': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'coordinates': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. 28.1833, 33.3667',
            }),
            'is_offshore': forms.CheckboxInput(attrs={'class': BASE_CHECKBOX_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['client'].required = False
        self.fields['project'].required = False
        self.fields['coordinates'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['project'].queryset = Project.objects.all().order_by('name')

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip().upper()
        if not code:
            raise ValidationError("Site code is required.")
        qs = Site.objects.filter(code__iexact=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Site code '{code}' already exists.")
        return code


# ==============================================================================
# 6. Petroleum Client Project Form
# ==============================================================================

class ProjectForm(forms.ModelForm):
    """
    Form for field campaigns, drilling programs, and commercial client projects.
    """
    class Meta:
        model = Project
        fields = [
            'code',
            'name',
            'client',
            'branch',
            'start_date',
            'end_date',
            'budget_usd',
            'status',
        ]
        widgets = {
            'code': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. PRJ-GUPCO-MORGAN-2026',
            }),
            'name': forms.TextInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'placeholder': 'e.g. Gulf of Suez Offshore Wellhead Workover',
            }),
            'client': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'branch': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
            'start_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'end_date': forms.DateInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'type': 'date',
            }),
            'budget_usd': forms.NumberInput(attrs={
                'class': BASE_INPUT_CLASSES,
                'step': '0.01',
                'placeholder': '0.00',
            }),
            'status': forms.Select(attrs={'class': BASE_SELECT_CLASSES}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.core.models import Branch
        self.fields['end_date'].required = False
        self.fields['budget_usd'].required = False
        self.fields['client'].queryset = Client.objects.all().order_by('name')
        self.fields['branch'].queryset = Branch.objects.filter(is_active=True).order_by('name')

    def clean_code(self):
        code = self.cleaned_data.get('code', '').strip().upper()
        if not code:
            raise ValidationError("Project code is required.")
        qs = Project.objects.filter(code__iexact=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(f"Project code '{code}' already exists.")
        return code

    def clean_budget_usd(self):
        budget = self.cleaned_data.get('budget_usd')
        if budget is not None and budget < Decimal('0.00'):
            raise ValidationError("Project budget cannot be negative.")
        return budget

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')
        if start and end and end < start:
            raise ValidationError({'end_date': "End date cannot precede project start date."})
        return cleaned_data


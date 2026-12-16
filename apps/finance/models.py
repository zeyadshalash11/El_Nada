"""
Data models and commercial business logic for the Financial Management domain.
Al Nada Oil Services Free Zone ERP (nada_erp).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Sum

from apps.core.models import AuditModel, TimeStampedModel


# ==============================================================================
# 1. Commercial Master Entities
# ==============================================================================

class Client(TimeStampedModel, AuditModel):
    """
    Oil & gas operator or corporate exploration and production client entity.
    """
    CURRENCY_CHOICES = [
        ('USD', 'US Dollar ($)'),
        ('EGP', 'Egyptian Pound (EGP)'),
    ]

    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Client Code",
        help_text="Unique client code (e.g., CLI-GUPCO-01)"
    )
    name = models.CharField(
        max_length=200,
        verbose_name="Client Name",
        help_text="Full legal business name (e.g., Gulf of Suez Petroleum Company)"
    )
    contact_person = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Contact Person"
    )
    email = models.EmailField(
        blank=True,
        verbose_name="Billing Email"
    )
    phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Contact Phone"
    )
    billing_address = models.TextField(
        blank=True,
        verbose_name="Billing Address"
    )
    tax_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Tax ID / Commercial Registry"
    )
    default_currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default='USD',
        verbose_name="Default Currency"
    )
    payment_terms_days = models.PositiveIntegerField(
        default=30,
        verbose_name="Payment Terms (Days)",
        help_text="Standard credit terms in days from invoice issuance"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Client"
        verbose_name_plural = "Clients"
        ordering = ['code']

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Project(TimeStampedModel, AuditModel):
    """
    Field campaign, drilling program, or service project contracted by a client.
    """
    STATUS_CHOICES = [
        ('PLANNING', 'Planning'),
        ('ACTIVE', 'Active'),
        ('COMPLETED', 'Completed'),
        ('ON_HOLD', 'On Hold'),
        ('CANCELLED', 'Cancelled'),
    ]

    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Project Code",
        help_text="Unique project identifier (e.g., PRJ-GUPCO-MORGAN-2026)"
    )
    name = models.CharField(
        max_length=200,
        verbose_name="Project Name"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='projects',
        verbose_name="Client Operator"
    )
    branch = models.ForeignKey(
        'core.Branch',
        on_delete=models.PROTECT,
        related_name='finance_projects',
        verbose_name="Operating Branch"
    )
    start_date = models.DateField(
        verbose_name="Start Date"
    )
    end_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="End Date"
    )
    budget_usd = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Budget (USD)"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='ACTIVE',
        db_index=True,
        verbose_name="Project Status"
    )

    class Meta:
        verbose_name = "Project"
        verbose_name_plural = "Projects"
        ordering = ['-start_date', 'code']

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Site(TimeStampedModel, AuditModel):
    """
    Specific drilling concession, wellhead rig pad, platform, or yard destination.
    """
    REGION_CHOICES = [
        ('WESTERN_DESERT', 'Western Desert'),
        ('GULF_OF_SUEZ', 'Gulf of Suez'),
        ('SINAI', 'Sinai Peninsula'),
        ('MEDITERRANEAN', 'Mediterranean Deepwater'),
        ('NILE_DELTA', 'Nile Delta'),
        ('UPPER_EGYPT', 'Upper Egypt'),
        ('FREE_ZONE_HUB', 'Free Zone Logistics Hub'),
    ]

    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Site Code",
        help_text="Unique site code (e.g., STE-MRG-14)"
    )
    name = models.CharField(
        max_length=200,
        verbose_name="Site / Rig Name"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sites',
        verbose_name="Assigned Project"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sites',
        verbose_name="Client"
    )
    region = models.CharField(
        max_length=50,
        choices=REGION_CHOICES,
        default='GULF_OF_SUEZ',
        verbose_name="Geographic Region"
    )
    coordinates = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="GPS Coordinates",
        help_text="Latitude, Longitude (e.g., 28.1833, 33.3667)"
    )
    is_offshore = models.BooleanField(
        default=False,
        verbose_name="Is Offshore Rig/Platform"
    )

    class Meta:
        verbose_name = "Site"
        verbose_name_plural = "Sites"
        ordering = ['region', 'name']

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Supplier(TimeStampedModel, AuditModel):
    """
    Third-party equipment vendor, tubular manufacturer, carrier, or subcontractor.
    """
    SUPPLIER_TYPE_CHOICES = [
        ('MANUFACTURER', 'Equipment / Tubular Manufacturer'),
        ('TRANSPORT_CARRIER', 'Heavy Transport & Logistics Carrier'),
        ('MANPOWER_AGENCY', 'Specialized Manpower Agency'),
        ('SERVICE_CONTRACTOR', 'Technical Service Contractor'),
        ('LOCAL_VENDOR', 'Local Consumables Vendor'),
    ]

    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Supplier Code",
        help_text="Unique vendor identifier (e.g., SUP-VAL-01)"
    )
    name = models.CharField(
        max_length=200,
        verbose_name="Supplier Name"
    )
    supplier_type = models.CharField(
        max_length=30,
        choices=SUPPLIER_TYPE_CHOICES,
        default='MANUFACTURER',
        verbose_name="Supplier Classification"
    )
    contact_person = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Contact Person"
    )
    email = models.EmailField(
        blank=True,
        verbose_name="Billing Email"
    )
    phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Contact Phone"
    )
    tax_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Tax ID / VAT Registry"
    )
    payment_terms_days = models.PositiveIntegerField(
        default=30,
        verbose_name="Payment Terms (Days)"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Supplier"
        verbose_name_plural = "Suppliers"
        ordering = ['code']

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


# ==============================================================================
# 2. Client Billing & Operational Activity Ingestion
# ==============================================================================

class ClientInvoice(TimeStampedModel, AuditModel):
    """
    Formal commercial invoice rendered to an oil & gas operator client.
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('SUBMITTED', 'Submitted to Client'),
        ('APPROVED', 'Client Approved'),
        ('PARTIALLY_PAID', 'Partially Paid'),
        ('PAID', 'Fully Paid'),
        ('CANCELLED', 'Cancelled'),
    ]

    CURRENCY_CHOICES = [
        ('USD', 'US Dollar ($)'),
        ('EGP', 'Egyptian Pound (EGP)'),
    ]

    invoice_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Invoice Number",
        help_text="Official tax invoice number (e.g., INV-2026-001)"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='invoices',
        verbose_name="Client"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoices',
        verbose_name="Project"
    )
    site = models.ForeignKey(
        Site,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='invoices',
        verbose_name="Site / Rig"
    )
    issue_date = models.DateField(
        verbose_name="Issue Date"
    )
    due_date = models.DateField(
        verbose_name="Due Date"
    )
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default='USD',
        verbose_name="Currency"
    )
    exchange_rate = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal('50.0000'),
        verbose_name="Dollar Rate (EGP per USD)",
        help_text="Current exchange rate in EGP per USD for currency conversion"
    )
    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Subtotal"
    )
    tax_rate_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Tax Rate (%)",
        help_text="Tax percentage (typically 0% for Egyptian Free Zone entities)"
    )
    tax_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Tax Amount"
    )
    discount_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Discount Amount"
    )
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Total Amount"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='DRAFT',
        db_index=True,
        verbose_name="Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes / Terms"
    )

    class Meta:
        verbose_name = "Client Invoice"
        verbose_name_plural = "Client Invoices"
        ordering = ['-issue_date', '-created_at']

    def __str__(self) -> str:
        return f"{self.invoice_number} ({self.client.code}) - {self.total_amount} {self.currency}"

    @property
    def equivalent_total(self) -> Decimal:
        """Calculates equivalent total in alternate currency (EGP if USD, USD if EGP)."""
        tot = Decimal(str(self.total_amount or '0.00'))
        rate = Decimal(str(self.exchange_rate or '50.0000'))
        if self.currency == 'USD':
            return (tot * rate).quantize(Decimal('0.01'))
        elif self.currency == 'EGP' and rate > Decimal('0.00'):
            return (tot / rate).quantize(Decimal('0.01'))
        return Decimal('0.00')

    def recalculate_totals(self) -> None:
        """
        Recalculates invoice subtotal, tax amount, and total net amount from all line items.
        """
        line_sum = self.line_items.aggregate(total=Sum('total_price'))['total'] or Decimal('0.00')
        self.subtotal = line_sum
        tax_pct = self.tax_rate_percent or Decimal('0.00')
        self.tax_amount = (self.subtotal * (tax_pct / Decimal('100.00'))).quantize(Decimal('0.01'))
        discount = self.discount_amount or Decimal('0.00')
        calc_total = self.subtotal + self.tax_amount - discount
        self.total_amount = max(Decimal('0.00'), calc_total)
        self.save(update_fields=['subtotal', 'tax_amount', 'total_amount', 'updated_at'])


class InvoiceLineItem(TimeStampedModel):
    """
    Itemized commercial billing entry within a client invoice across six business streams.
    """
    LINE_TYPE_CHOICES = [
        ('TIMESHEET', 'Field Personnel Timesheet'),
        ('TRIP_TICKET', 'Overland Logistics Trip Ticket'),
        ('EQUIPMENT_RENTAL', 'Drilling Equipment Day-Rate Rental'),
        ('MANPOWER_SUPPLY', 'Rig Crew Manpower Supply'),
        ('SPARE_PARTS', 'Warehouse Spare Parts / Consumables'),
        ('PASS_THROUGH_SUPPLY', 'Third-Party Drop-Ship Pass-Through'),
        ('OTHER', 'Standby / Demurrage / Laboratory Fees'),
    ]

    invoice = models.ForeignKey(
        ClientInvoice,
        on_delete=models.CASCADE,
        related_name='line_items',
        verbose_name="Invoice"
    )
    line_type = models.CharField(
        max_length=30,
        choices=LINE_TYPE_CHOICES,
        verbose_name="Billing Stream"
    )
    description = models.CharField(
        max_length=255,
        verbose_name="Description"
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('1.00'),
        verbose_name="Quantity"
    )
    unit_of_measure = models.CharField(
        max_length=50,
        default='EACH',
        verbose_name="Unit of Measure"
    )
    unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Unit Price"
    )
    total_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Total Price"
    )
    operational_reference = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Operational Reference",
        help_text="Originating ticket/manifest/contract identifier"
    )

    class Meta:
        verbose_name = "Invoice Line Item"
        verbose_name_plural = "Invoice Line Items"
        ordering = ['id']

    def __str__(self) -> str:
        return f"{self.line_type}: {self.description} ({self.total_price})"

    def clean(self):
        if self.quantity is not None and self.unit_price is not None:
            calc = (self.quantity * self.unit_price).quantize(Decimal('0.01'))
            if self.total_price is None or self.total_price == Decimal('0.00'):
                self.total_price = calc

    def save(self, *args, **kwargs):
        if self.quantity is not None and self.unit_price is not None:
            if not self.total_price:
                self.total_price = (self.quantity * self.unit_price).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)


class TimesheetEntry(TimeStampedModel, AuditModel):
    """
    Field engineer, technician, or specialist manpower daily work log for client billing.
    """
    entry_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Entry Number",
        help_text="Unique timesheet identifier (e.g., TS-2026-001)"
    )
    employee_name = models.CharField(
        max_length=150,
        verbose_name="Personnel Name"
    )
    role_title = models.CharField(
        max_length=150,
        verbose_name="Role / Trade Title",
        help_text="e.g. Senior Directional Driller, Mud Engineer, NDT Inspector"
    )
    date = models.DateField(
        verbose_name="Service Date"
    )
    hours_regular = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('8.00'),
        verbose_name="Regular Hours"
    )
    hours_overtime = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Overtime Hours"
    )
    day_rate = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Day Rate",
        help_text="Fixed day rate if contracted per 12/24hr shift"
    )
    hourly_rate = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Hourly Rate"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='timesheets',
        verbose_name="Client"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name='timesheets',
        verbose_name="Project"
    )
    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name='timesheets',
        verbose_name="Site / Rig"
    )
    is_billed = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="Is Billed"
    )
    invoice = models.ForeignKey(
        ClientInvoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='billed_timesheets',
        verbose_name="Billed Invoice"
    )

    class Meta:
        verbose_name = "Timesheet Entry"
        verbose_name_plural = "Timesheet Entries"
        ordering = ['-date', 'entry_number']

    def __str__(self) -> str:
        return f"{self.entry_number}: {self.employee_name} ({self.date})"

    def calculate_billable_amount(self) -> Decimal:
        """
        Calculates the billable amount.
        If a day_rate is established (> 0):
          base = day_rate
          overtime = hours_overtime * hourly_rate * 1.5 (if hourly_rate > 0)
          return base + overtime
        Else:
          regular = hours_regular * hourly_rate
          overtime = hours_overtime * hourly_rate * 1.5
          return regular + overtime
        """
        day_rt = self.day_rate or Decimal('0.00')
        hr_rt = self.hourly_rate or Decimal('0.00')
        h_reg = self.hours_regular or Decimal('0.00')
        h_ot = self.hours_overtime or Decimal('0.00')

        if day_rt > Decimal('0.00'):
            ot_amt = (h_ot * hr_rt * Decimal('1.50')) if hr_rt > Decimal('0.00') else Decimal('0.00')
            return (day_rt + ot_amt).quantize(Decimal('0.01'))
        else:
            reg_amt = h_reg * hr_rt
            ot_amt = h_ot * hr_rt * Decimal('1.50')
            return (reg_amt + ot_amt).quantize(Decimal('0.01'))


class TripTicket(TimeStampedModel, AuditModel):
    """
    Overland transit trip ticket tracking oil, drilling water, or equipment hauling by kilometer.
    """
    CARGO_TYPE_CHOICES = [
        ('CRUDE_OIL', 'Crude Oil Hauling'),
        ('DRILLING_WATER', 'Drilling Water Hauling'),
        ('POTABLE_WATER', 'Potable Camp Water'),
        ('TUBULARS', 'Drill Pipe / Casing Tubulars'),
        ('HEAVY_EQUIPMENT', 'Rig Heavy Machinery'),
    ]

    ticket_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Trip Ticket Number",
        help_text="Unique trip identifier (e.g., TRP-2026-101)"
    )
    dispatch_manifest = models.ForeignKey(
        'logistics_freight.DispatchManifest',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='trip_tickets',
        verbose_name="Logistics Dispatch Manifest"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='trip_tickets',
        verbose_name="Client"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name='trip_tickets',
        verbose_name="Project"
    )
    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name='trip_tickets',
        verbose_name="Destination Site"
    )
    origin = models.CharField(
        max_length=150,
        verbose_name="Origin Location"
    )
    destination = models.CharField(
        max_length=150,
        verbose_name="Destination Location"
    )
    departure_date = models.DateField(
        verbose_name="Departure Date"
    )
    arrival_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Arrival Date"
    )
    cargo_type = models.CharField(
        max_length=30,
        choices=CARGO_TYPE_CHOICES,
        default='CRUDE_OIL',
        verbose_name="Cargo Classification"
    )
    truck_plate = models.CharField(
        max_length=50,
        verbose_name="Truck License Plate"
    )
    driver_name = models.CharField(
        max_length=150,
        verbose_name="Driver Name"
    )
    start_odometer_km = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Start Odometer (KM)"
    )
    end_odometer_km = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="End Odometer (KM)"
    )
    distance_km = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Billed Distance (KM)"
    )
    rate_per_km = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Rate per KM"
    )
    base_trip_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Base Trip Charge / Mob Fee"
    )
    is_billed = models.BooleanField(
        default=False,
        db_index=True,
        verbose_name="Is Billed"
    )
    invoice = models.ForeignKey(
        ClientInvoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='billed_trip_tickets',
        verbose_name="Billed Invoice"
    )

    class Meta:
        verbose_name = "Trip Ticket"
        verbose_name_plural = "Trip Tickets"
        ordering = ['-departure_date', 'ticket_number']

    def __str__(self) -> str:
        return f"{self.ticket_number}: {self.origin} -> {self.destination} ({self.cargo_type})"

    def clean(self):
        if self.end_odometer_km and self.start_odometer_km:
            if self.end_odometer_km > self.start_odometer_km and (not self.distance_km or self.distance_km == Decimal('0.00')):
                self.distance_km = self.end_odometer_km - self.start_odometer_km

    def save(self, *args, **kwargs):
        if self.end_odometer_km and self.start_odometer_km:
            if self.end_odometer_km > self.start_odometer_km and (not self.distance_km or self.distance_km == Decimal('0.00')):
                self.distance_km = self.end_odometer_km - self.start_odometer_km
        super().save(*args, **kwargs)

    def calculate_trip_cost(self) -> Decimal:
        """
        Calculates trip transport cost: (distance_km * rate_per_km) + base_trip_charge.
        If distance_km is 0 but odometer readings exist, uses odometer difference.
        """
        dist = self.distance_km or Decimal('0.00')
        if dist <= Decimal('0.00') and self.end_odometer_km and self.start_odometer_km:
            if self.end_odometer_km > self.start_odometer_km:
                dist = self.end_odometer_km - self.start_odometer_km

        rate = self.rate_per_km or Decimal('0.00')
        base = self.base_trip_charge or Decimal('0.00')
        cost = (dist * rate) + base
        return cost.quantize(Decimal('0.01'))


# ==============================================================================
# 3. Supplier Accounts Payable (AP)
# ==============================================================================

class SupplierBill(TimeStampedModel, AuditModel):
    """
    Accounts payable bill received from a vendor, manufacturer, or transport subcontractor.
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('APPROVED', 'Approved for Payment'),
        ('PAID', 'Settled / Paid'),
        ('CANCELLED', 'Cancelled'),
    ]

    CURRENCY_CHOICES = [
        ('USD', 'US Dollar ($)'),
        ('EGP', 'Egyptian Pound (EGP)'),
    ]

    bill_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Bill / Voucher Number",
        help_text="Supplier invoice or internal voucher number (e.g., BIL-2026-055)"
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='bills',
        verbose_name="Supplier"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='supplier_bills',
        verbose_name="Project"
    )
    reference_po = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Reference PO / Agreement"
    )
    bill_date = models.DateField(
        verbose_name="Bill Date"
    )
    due_date = models.DateField(
        verbose_name="Due Date"
    )
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default='USD',
        verbose_name="Currency"
    )
    exchange_rate = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal('50.0000'),
        verbose_name="Dollar Rate (EGP per USD)",
        help_text="Current exchange rate in EGP per USD for currency conversion"
    )
    subtotal = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Subtotal"
    )
    tax_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Tax Amount"
    )
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Total Amount"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='DRAFT',
        db_index=True,
        verbose_name="Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes"
    )

    class Meta:
        verbose_name = "Supplier Bill (AP)"
        verbose_name_plural = "Supplier Bills (AP)"
        ordering = ['-bill_date', '-created_at']

    def __str__(self) -> str:
        return f"{self.bill_number} ({self.supplier.code}) - {self.total_amount} {self.currency}"

    @property
    def equivalent_total(self) -> Decimal:
        """Calculates equivalent total in alternate currency (EGP if USD, USD if EGP)."""
        tot = Decimal(str(self.total_amount or '0.00'))
        rate = Decimal(str(self.exchange_rate or '50.0000'))
        if self.currency == 'USD':
            return (tot * rate).quantize(Decimal('0.01'))
        elif self.currency == 'EGP' and rate > Decimal('0.00'):
            return (tot / rate).quantize(Decimal('0.01'))
        return Decimal('0.00')

    def recalculate_totals(self) -> None:
        """
        Recalculates total cost from line items plus taxes.
        """
        line_sum = self.line_items.aggregate(total=Sum('total_cost'))['total'] or Decimal('0.00')
        self.subtotal = line_sum
        tax = self.tax_amount or Decimal('0.00')
        self.total_amount = self.subtotal + tax
        self.save(update_fields=['subtotal', 'total_amount', 'updated_at'])


class SupplierBillLineItem(TimeStampedModel):
    """
    Line item for a supplier bill detailing the cost incurred.
    """
    EXPENSE_CATEGORY_CHOICES = [
        ('EQUIPMENT_SUBLEASE', 'Tubular & Tool Sublease'),
        ('FREIGHT_CARRIER', 'Third-Party Freight Carrier'),
        ('MANPOWER_SUBCONTRACT', 'Manpower Subcontracting'),
        ('SPARE_PARTS_PROCUREMENT', 'Spare Parts Procurement'),
        ('SITE_SERVICES', 'Rig Site Technical Services'),
        ('OTHER', 'General Procurement'),
    ]

    bill = models.ForeignKey(
        SupplierBill,
        on_delete=models.CASCADE,
        related_name='line_items',
        verbose_name="Supplier Bill"
    )
    description = models.CharField(
        max_length=255,
        verbose_name="Description"
    )
    expense_category = models.CharField(
        max_length=30,
        choices=EXPENSE_CATEGORY_CHOICES,
        default='SPARE_PARTS_PROCUREMENT',
        verbose_name="Expense Category"
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('1.00'),
        verbose_name="Quantity"
    )
    unit_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Unit Cost"
    )
    total_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Total Cost"
    )

    class Meta:
        verbose_name = "Supplier Bill Line Item"
        verbose_name_plural = "Supplier Bill Line Items"
        ordering = ['id']

    def __str__(self) -> str:
        return f"{self.expense_category}: {self.description} ({self.total_cost})"

    def clean(self):
        if self.quantity is not None and self.unit_cost is not None:
            calc = (self.quantity * self.unit_cost).quantize(Decimal('0.01'))
            if self.total_cost is None or self.total_cost == Decimal('0.00'):
                self.total_cost = calc

    def save(self, *args, **kwargs):
        if self.quantity is not None and self.unit_cost is not None:
            if not self.total_cost:
                self.total_cost = (self.quantity * self.unit_cost).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)


# ==============================================================================
# 4. Back-to-Back Deals Profitability
# ==============================================================================

class BackToBackDeal(TimeStampedModel, AuditModel):
    """
    Back-to-back commercial arrangement where Al Nada acts as the primary contractor
    to a client operator and subcontracts equipment, freight, or services from a supplier.
    """
    DEAL_TYPE_CHOICES = [
        ('EQUIPMENT_SUBLEASE', 'Downhole Tool Sublease'),
        ('FREIGHT_SUBCONTRACT', 'Heavy Transport Subcontract'),
        ('PASS_THROUGH_SUPPLY', 'Pass-Through Drop-Ship Supply'),
        ('MANPOWER_OUTSOURCE', 'Specialist Rig Crew Outsource'),
        ('COMMODITY_BROKERAGE', 'Chemicals / Fuel Brokerage'),
    ]

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('ACTIVE', 'Active in Execution'),
        ('SETTLED', 'Financially Settled'),
        ('CANCELLED', 'Cancelled'),
    ]

    CURRENCY_CHOICES = [
        ('USD', 'US Dollar ($)'),
        ('EGP', 'Egyptian Pound (EGP)'),
    ]

    deal_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Deal Number",
        help_text="Unique back-to-back deal identifier (e.g., B2B-2026-001)"
    )
    title = models.CharField(
        max_length=200,
        verbose_name="Deal Title / Description"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='back_to_back_deals',
        verbose_name="Client"
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='back_to_back_deals',
        verbose_name="Supplier / Subcontractor"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='back_to_back_deals',
        verbose_name="Project"
    )
    site = models.ForeignKey(
        Site,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='back_to_back_deals',
        verbose_name="Site / Rig"
    )
    deal_type = models.CharField(
        max_length=30,
        choices=DEAL_TYPE_CHOICES,
        default='EQUIPMENT_SUBLEASE',
        verbose_name="Deal Type"
    )
    client_invoice = models.ForeignKey(
        ClientInvoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='back_to_back_deals',
        verbose_name="Client Invoice"
    )
    supplier_bill = models.ForeignKey(
        SupplierBill,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='back_to_back_deals',
        verbose_name="Supplier Bill"
    )
    client_revenue = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Client Revenue (Billing)"
    )
    supplier_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Supplier Cost (Expense)"
    )
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default='USD',
        verbose_name="Currency"
    )
    exchange_rate = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        default=Decimal('50.0000'),
        verbose_name="Dollar Rate (EGP per USD)",
        help_text="Current exchange rate in EGP per USD for currency conversion"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='DRAFT',
        db_index=True,
        verbose_name="Deal Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Deal Notes / Scope"
    )

    class Meta:
        verbose_name = "Back-to-Back Deal"
        verbose_name_plural = "Back-to-Back Deals"
        ordering = ['-created_at', 'deal_number']

    def __str__(self) -> str:
        return f"{self.deal_number}: {self.title} (Net: {self.calculate_gross_profit()} {self.currency})"

    def clean(self):
        if self.client_revenue is not None and self.client_revenue < Decimal('0.00'):
            raise ValidationError({'client_revenue': 'Client revenue cannot be negative.'})
        if self.supplier_cost is not None and self.supplier_cost < Decimal('0.00'):
            raise ValidationError({'supplier_cost': 'Supplier cost cannot be negative.'})
        if self.exchange_rate is not None and self.exchange_rate <= Decimal('0.00'):
            raise ValidationError({'exchange_rate': 'Dollar exchange rate must be greater than zero.'})

    @property
    def equivalent_revenue(self) -> Decimal:
        """Calculates equivalent revenue in alternate currency (EGP if USD, USD if EGP)."""
        rev = self.client_revenue or Decimal('0.00')
        rate = self.exchange_rate or Decimal('50.0000')
        if self.currency == 'USD':
            return (rev * rate).quantize(Decimal('0.01'))
        elif self.currency == 'EGP' and rate > Decimal('0.00'):
            return (rev / rate).quantize(Decimal('0.01'))
        return Decimal('0.00')

    @property
    def equivalent_cost(self) -> Decimal:
        """Calculates equivalent cost in alternate currency (EGP if USD, USD if EGP)."""
        cost = self.supplier_cost or Decimal('0.00')
        rate = self.exchange_rate or Decimal('50.0000')
        if self.currency == 'USD':
            return (cost * rate).quantize(Decimal('0.01'))
        elif self.currency == 'EGP' and rate > Decimal('0.00'):
            return (cost / rate).quantize(Decimal('0.01'))
        return Decimal('0.00')

    @property
    def equivalent_profit(self) -> Decimal:
        """Calculates equivalent gross profit in alternate currency."""
        profit = self.calculate_gross_profit()
        rate = self.exchange_rate or Decimal('50.0000')
        if self.currency == 'USD':
            return (profit * rate).quantize(Decimal('0.01'))
        elif self.currency == 'EGP' and rate > Decimal('0.00'):
            return (profit / rate).quantize(Decimal('0.01'))
        return Decimal('0.00')

    def calculate_gross_profit(self) -> Decimal:
        """
        Gross profit = Client Revenue - Supplier Cost.
        """
        rev = self.client_revenue or Decimal('0.00')
        cost = self.supplier_cost or Decimal('0.00')
        return (rev - cost).quantize(Decimal('0.01'))

    def calculate_profit_margin(self) -> Decimal:
        """
        Gross profit margin percentage:
        ((Client Revenue - Supplier Cost) / Client Revenue) * 100.
        Protected against division by zero: returns Decimal('0.00') when client_revenue <= 0.
        """
        rev = self.client_revenue or Decimal('0.00')
        if rev <= Decimal('0.00'):
            return Decimal('0.00')
        profit = self.calculate_gross_profit()
        margin = (profit / rev) * Decimal('100.00')
        return margin.quantize(Decimal('0.01'))

    @property
    def is_profitable(self) -> bool:
        return self.calculate_gross_profit() > Decimal('0.00')

    @property
    def is_loss_making(self) -> bool:
        return self.calculate_gross_profit() < Decimal('0.00')


# ==============================================================================
# 5. Site Custody Liquidation (تصفية العهدة)
# ==============================================================================

class SiteCustodyFloat(TimeStampedModel, AuditModel):
    """
    Petty cash or operational advance float (سلفة / عهدة موقع) disbursed to a field engineer.
    """
    STATUS_CHOICES = [
        ('ACTIVE', 'Active / Disbursed'),
        ('PENDING_LIQUIDATION', 'Pending Liquidation Audit'),
        ('LIQUIDATED', 'Fully Liquidated & Reconciled'),
        ('CLOSED', 'Closed'),
    ]

    CURRENCY_CHOICES = [
        ('EGP', 'Egyptian Pound (EGP)'),
        ('USD', 'US Dollar ($)'),
    ]

    float_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Custody Float ID",
        help_text="Unique custody advance identifier (e.g., CST-2026-015)"
    )
    custodian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='custody_floats',
        verbose_name="Custodian Engineer / Staff"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name='custody_floats',
        verbose_name="Project"
    )
    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name='custody_floats',
        verbose_name="Rig / Field Site"
    )
    advance_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name="Advance Amount Disbursed"
    )
    advance_date = models.DateField(
        verbose_name="Disbursement Date"
    )
    currency = models.CharField(
        max_length=3,
        choices=CURRENCY_CHOICES,
        default='EGP',
        verbose_name="Currency"
    )
    status = models.CharField(
        max_length=25,
        choices=STATUS_CHOICES,
        default='ACTIVE',
        db_index=True,
        verbose_name="Custody Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Disbursement Notes"
    )

    class Meta:
        verbose_name = "Site Custody Float (عهدة موقع)"
        verbose_name_plural = "Site Custody Floats (عهد المواقع)"
        ordering = ['-advance_date', 'float_number']

    def __str__(self) -> str:
        return f"{self.float_number}: {self.custodian} ({self.advance_amount} {self.currency}) [{self.site.name}]"

    def total_liquidated(self) -> Decimal:
        """
        Calculates total expenses submitted across approved or audited liquidations.
        """
        total = Decimal('0.00')
        valid_liquidations = self.liquidations.exclude(status='REJECTED')
        for liq in valid_liquidations:
            total += liq.calculate_total_expenses()
        return total.quantize(Decimal('0.01'))

    def remaining_balance(self) -> Decimal:
        """
        Advance amount minus total liquidated expenses.
        """
        advance = self.advance_amount or Decimal('0.00')
        return (advance - self.total_liquidated()).quantize(Decimal('0.01'))


class CustodyLiquidation(TimeStampedModel, AuditModel):
    """
    Formal liquidation report submitted by a site engineer reconciling cash expenses.
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('SUBMITTED', 'Submitted by Custodian'),
        ('AUDITED', 'Audited by Finance'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    liquidation_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Liquidation Reference",
        help_text="Unique liquidation identifier (e.g., LIQ-2026-088)"
    )
    custody_float = models.ForeignKey(
        SiteCustodyFloat,
        on_delete=models.PROTECT,
        related_name='liquidations',
        verbose_name="Parent Custody Float"
    )
    liquidation_date = models.DateField(
        verbose_name="Liquidation Date"
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='DRAFT',
        db_index=True,
        verbose_name="Audit Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Audit Remarks / Explanation"
    )

    class Meta:
        verbose_name = "Custody Liquidation (تصفية عهدة)"
        verbose_name_plural = "Custody Liquidations (تصفيات العهد)"
        ordering = ['-liquidation_date', 'liquidation_number']

    def __str__(self) -> str:
        return f"{self.liquidation_number} for {self.custody_float.float_number} ({self.status})"

    def calculate_total_opex(self) -> Decimal:
        """
        Sums all site operating expenses (OPEX).
        """
        val = self.expense_lines.filter(expense_type='OPEX').aggregate(total=Sum('amount'))['total']
        return (val or Decimal('0.00')).quantize(Decimal('0.01'))

    def calculate_total_g_and_a(self) -> Decimal:
        """
        Sums all general and administrative expenses (G&A).
        """
        val = self.expense_lines.filter(expense_type='G_AND_A').aggregate(total=Sum('amount'))['total']
        return (val or Decimal('0.00')).quantize(Decimal('0.01'))

    def calculate_total_expenses(self) -> Decimal:
        """
        Total expenses = OpEx + G&A.
        """
        return (self.calculate_total_opex() + self.calculate_total_g_and_a()).quantize(Decimal('0.01'))

    def calculate_settlement_balance(self) -> Decimal:
        """
        Settlement Balance = Float Advance Amount - Total Expenses.
        Positive (>0): Cash surplus returned to company treasury.
        Negative (<0): Custodian overspent; company owes reimbursement to custodian.
        """
        advance = self.custody_float.advance_amount or Decimal('0.00')
        expenses = self.calculate_total_expenses()
        return (advance - expenses).quantize(Decimal('0.01'))


class CustodyExpenseLine(TimeStampedModel):
    """
    Individual receipted cash disbursement entry categorized into OpEx or G&A.
    """
    EXPENSE_TYPE_CHOICES = [
        ('OPEX', 'Operating Expense (مصروفات تشغيلية)'),
        ('G_AND_A', 'General & Administrative (مصروفات إدارية)'),
    ]

    EXPENSE_CATEGORY_CHOICES = [
        # OpEx categories
        ('RIG_FUEL_LUBRICANTS', 'Rig Generator Fuel & Lubricants'),
        ('EQUIPMENT_REPAIR', 'Emergency Field Equipment Repair'),
        ('LOCAL_TRANSPORT_TOLLS', 'Desert Transit Road Tolls & Escort'),
        ('CREW_MEALS_CATERING', 'Site Crew Meals & Field Catering'),
        ('SITE_PPE_SAFETY', 'Emergency Rig Site PPE & Safety Supplies'),
        ('WELLSITE_CONSUMABLES', 'Wellsite Consumables & Minor Hardware'),
        # G&A categories
        ('OFFICE_SUPPLIES', 'Site Office Supplies & Stationery'),
        ('COMMUNICATIONS', 'Field Satellite/Mobile Communication Cards'),
        ('SUPERVISOR_TRAVEL', 'Field Supervisor Travel & Lodging'),
        ('GOVERNMENT_PERMITS', 'Local Concession Permits & Stamping'),
        ('MISC_ADMIN', 'Miscellaneous Site Administration'),
    ]

    liquidation = models.ForeignKey(
        CustodyLiquidation,
        on_delete=models.CASCADE,
        related_name='expense_lines',
        verbose_name="Custody Liquidation"
    )
    expense_date = models.DateField(
        verbose_name="Receipt Date"
    )
    expense_type = models.CharField(
        max_length=10,
        choices=EXPENSE_TYPE_CHOICES,
        default='OPEX',
        db_index=True,
        verbose_name="Expense Classification"
    )
    expense_category = models.CharField(
        max_length=35,
        choices=EXPENSE_CATEGORY_CHOICES,
        verbose_name="Category"
    )
    description = models.CharField(
        max_length=255,
        verbose_name="Description / Reason"
    )
    receipt_number = models.CharField(
        max_length=100,
        verbose_name="Receipt / Voucher Number"
    )
    vendor_name = models.CharField(
        max_length=150,
        verbose_name="Vendor / Payee Name"
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name="Amount"
    )
    receipt_attachment = models.FileField(
        upload_to='custody_receipts/',
        blank=True,
        null=True,
        verbose_name="Receipt Document / Photo"
    )

    class Meta:
        verbose_name = "Custody Expense Line"
        verbose_name_plural = "Custody Expense Lines"
        ordering = ['expense_date', 'id']

    def __str__(self) -> str:
        return f"[{self.expense_type}] {self.description}: {self.amount}"


# ==============================================================================
# 6. Third-Party Pass-Through Supply (Drop-Ship)
# ==============================================================================

class PassThroughSupply(TimeStampedModel, AuditModel):
    """
    Drop-ship procurement transaction where equipment, tubulars, or specialty spares
    are procured from a supplier and delivered directly to the client wellhead/site
    WITHOUT physical storage in Al Nada's warehouses.

    INVARIANT RULE:
    Pass-through transactions NEVER touch `WarehouseStock` and NEVER create `StockMovement`.
    """
    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('ORDERED_WITH_SUPPLIER', 'Ordered with Supplier'),
        ('IN_TRANSIT_DIRECT', 'In Direct Transit to Site'),
        ('DELIVERED_TO_SITE', 'Delivered & Accepted at Site'),
        ('BILLED_TO_CLIENT', 'Billed to Client'),
        ('CANCELLED', 'Cancelled'),
    ]

    transaction_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Transaction Number",
        help_text="Unique pass-through identifier (e.g., PTS-2026-004)"
    )
    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='pass_through_supplies',
        verbose_name="Procurement Supplier"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='pass_through_supplies',
        verbose_name="Receiving Client"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.PROTECT,
        related_name='pass_through_supplies',
        verbose_name="Project"
    )
    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name='pass_through_supplies',
        verbose_name="Destination Rig / Site"
    )
    inventory_item = models.ForeignKey(
        'inventory_supplies.InventoryItem',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='pass_through_records',
        verbose_name="Catalog SKU (Informational Only)",
        help_text="Optional reference to catalog specification. Does NOT increment physical stock."
    )
    item_description = models.CharField(
        max_length=255,
        verbose_name="Item Description / Specification"
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('1.00'),
        verbose_name="Quantity"
    )
    unit_of_measure = models.CharField(
        max_length=50,
        default='PIECE',
        verbose_name="Unit of Measure"
    )
    supplier_unit_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Supplier Unit Cost"
    )
    supplier_total_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Supplier Total Cost"
    )
    client_unit_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Client Unit Price"
    )
    client_total_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Client Total Price"
    )
    supplier_po_reference = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Supplier PO Reference"
    )
    client_delivery_ticket = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Client Rig Receipt / Delivery Note"
    )
    delivery_date = models.DateField(
        verbose_name="Direct Delivery Date"
    )
    status = models.CharField(
        max_length=25,
        choices=STATUS_CHOICES,
        default='DRAFT',
        db_index=True,
        verbose_name="Delivery Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes"
    )

    class Meta:
        verbose_name = "Pass-Through Supply (Drop-Ship)"
        verbose_name_plural = "Pass-Through Supplies (Drop-Ship)"
        ordering = ['-delivery_date', 'transaction_number']

    def __str__(self) -> str:
        return f"{self.transaction_number}: {self.item_description} ({self.client.code} <- {self.supplier.code})"

    def clean(self):
        if self.quantity is not None:
            if self.supplier_unit_cost is not None and (not self.supplier_total_cost or self.supplier_total_cost == Decimal('0.00')):
                self.supplier_total_cost = (self.quantity * self.supplier_unit_cost).quantize(Decimal('0.01'))
            if self.client_unit_price is not None and (not self.client_total_price or self.client_total_price == Decimal('0.00')):
                self.client_total_price = (self.quantity * self.client_unit_price).quantize(Decimal('0.01'))

    def save(self, *args, **kwargs):
        if self.quantity is not None:
            if self.supplier_unit_cost is not None and not self.supplier_total_cost:
                self.supplier_total_cost = (self.quantity * self.supplier_unit_cost).quantize(Decimal('0.01'))
            if self.client_unit_price is not None and not self.client_total_price:
                self.client_total_price = (self.quantity * self.client_unit_price).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)

    def calculate_gross_profit(self) -> Decimal:
        """
        Gross profit = Client Total Price - Supplier Total Cost.
        """
        client_tot = self.client_total_price or Decimal('0.00')
        supp_tot = self.supplier_total_cost or Decimal('0.00')
        return (client_tot - supp_tot).quantize(Decimal('0.01'))

    def calculate_profit_margin(self) -> Decimal:
        """
        Profit margin percentage:
        ((Client Total Price - Supplier Total Cost) / Client Total Price) * 100.
        Guarded against zero division.
        """
        client_tot = self.client_total_price or Decimal('0.00')
        if client_tot <= Decimal('0.00'):
            return Decimal('0.00')
        profit = self.calculate_gross_profit()
        margin = (profit / client_tot) * Decimal('100.00')
        return margin.quantize(Decimal('0.01'))


# ==============================================================================
# 7. Contract Line-Item Scope Verification Engine
# ==============================================================================

@dataclass
class ScopeValidationResult:
    """
    Structured outcome returned by ContractSchedule.validate_service_request().
    """
    is_in_scope: bool
    status_code: str
    message: str
    schedule_item: Optional['ContractScheduleItem'] = None
    authorized_rate: Optional[Decimal] = None
    available_quantity: Optional[Decimal] = None


class ContractSchedule(TimeStampedModel, AuditModel):
    """
    Master contractual schedule of agreed line-item rates, quantities, and scopes.
    """
    schedule_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Schedule Number",
        help_text="Unique schedule identifier (e.g., SCH-2026-GUPCO-01)"
    )
    contract_reference = models.CharField(
        max_length=100,
        verbose_name="Contract Reference / Agreement ID"
    )
    client = models.ForeignKey(
        Client,
        on_delete=models.PROTECT,
        related_name='contract_schedules',
        verbose_name="Client Operator"
    )
    project = models.ForeignKey(
        Project,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='contract_schedules',
        verbose_name="Project"
    )
    title = models.CharField(
        max_length=200,
        verbose_name="Schedule Title",
        help_text="e.g. Authorized Downhole Tools & Flowline Rate Schedule"
    )
    start_date = models.DateField(
        verbose_name="Effective Start Date"
    )
    end_date = models.DateField(
        verbose_name="Effective End Date"
    )
    ceiling_budget_usd = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Authorized Ceiling Budget (USD)"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Contract Schedule"
        verbose_name_plural = "Contract Schedules"
        ordering = ['-start_date', 'schedule_number']

    def __str__(self) -> str:
        return f"{self.schedule_number}: {self.title} ({self.client.code})"

    def validate_service_request(
        self,
        item_code: str,
        requested_quantity: Decimal,
        proposed_rate: Optional[Decimal] = None,
        as_of_date=None
    ) -> ScopeValidationResult:
        """
        Validates an operational or billing service request against contract schedule terms.

        Checks performed:
        1. SCHEDULE_EXPIRED: Schedule is inactive or as_of_date is outside [start_date, end_date].
        2. OUT_OF_SCOPE_UNLISTED: Item code does not exist in schedule line items.
        3. OUT_OF_SCOPE_INACTIVE: Item code is marked inactive in the schedule.
        4. QUANTITY_EXCEEDED: Requested quantity exceeds remaining authorized cap.
        5. RATE_MISMATCH: Proposed unit rate differs from contractually agreed unit rate.
        6. IN_SCOPE: Request complies with contractual parameters.
        """
        req_qty = Decimal(str(requested_quantity))

        # Check 1: Schedule Active & Date Range
        if not self.is_active:
            return ScopeValidationResult(
                is_in_scope=False,
                status_code='SCHEDULE_EXPIRED',
                message=f"Contract schedule '{self.schedule_number}' is marked inactive."
            )

        if as_of_date is not None:
            if as_of_date < self.start_date or as_of_date > self.end_date:
                return ScopeValidationResult(
                    is_in_scope=False,
                    status_code='SCHEDULE_EXPIRED',
                    message=(
                        f"Request date {as_of_date} falls outside active contract schedule term "
                        f"({self.start_date} to {self.end_date})."
                    )
                )

        # Check 2: Item Existence
        try:
            item = self.line_items.get(item_code=item_code)
        except ContractScheduleItem.DoesNotExist:
            return ScopeValidationResult(
                is_in_scope=False,
                status_code='OUT_OF_SCOPE_UNLISTED',
                message=f"Item code '{item_code}' is not listed in contract schedule '{self.schedule_number}'."
            )

        # Check 3: Item Active
        if not item.is_active:
            return ScopeValidationResult(
                is_in_scope=False,
                status_code='OUT_OF_SCOPE_INACTIVE',
                message=f"Schedule line item '{item_code}' is inactive / suspended.",
                schedule_item=item,
                authorized_rate=item.agreed_unit_rate,
                available_quantity=item.remaining_quantity
            )

        # Check 4: Quantity Cap
        total_projected = item.consumed_quantity + req_qty
        if total_projected > item.max_authorized_quantity:
            avail = item.remaining_quantity
            return ScopeValidationResult(
                is_in_scope=False,
                status_code='QUANTITY_EXCEEDED',
                message=(
                    f"Requested quantity {req_qty} exceeds remaining authorized allowance ({avail}) "
                    f"under contract schedule '{self.schedule_number}'."
                ),
                schedule_item=item,
                authorized_rate=item.agreed_unit_rate,
                available_quantity=avail
            )

        # Check 5: Proposed Unit Rate Mismatch
        if proposed_rate is not None:
            prop_rate = Decimal(str(proposed_rate)).quantize(Decimal('0.01'))
            agreed_rate = item.agreed_unit_rate.quantize(Decimal('0.01'))
            if prop_rate != agreed_rate:
                return ScopeValidationResult(
                    is_in_scope=False,
                    status_code='RATE_MISMATCH',
                    message=(
                        f"Proposed rate {prop_rate} diverges from agreed contractual rate {agreed_rate} "
                        f"for item '{item_code}'."
                    ),
                    schedule_item=item,
                    authorized_rate=item.agreed_unit_rate,
                    available_quantity=item.remaining_quantity
                )

        # Check 6: Success - In Scope
        return ScopeValidationResult(
            is_in_scope=True,
            status_code='IN_SCOPE',
            message=f"Service request for '{item_code}' ({req_qty} {item.unit_of_measure}) is authorized and in-scope.",
            schedule_item=item,
            authorized_rate=item.agreed_unit_rate,
            available_quantity=item.remaining_quantity
        )


class ContractScheduleItem(TimeStampedModel):
    """
    Authorized line-item scope within a contract schedule with rate and quantity caps.
    """
    SERVICE_CATEGORY_CHOICES = [
        ('DRILLING_TOOL', 'Downhole Drilling Tubular Rental'),
        ('EQUIPMENT_RENTAL', 'Handling & Surface Equipment Rental'),
        ('SPARE_PARTS', 'Warehouse Spare Parts / Consumables'),
        ('PER_KM_TRANSPORT', 'Overland Per-KM Heavy Haulage'),
        ('MANPOWER_SUPPLY', 'Specialized Rig Crew Manpower'),
        ('PASS_THROUGH_SUPPLY', 'Drop-Ship Pass-Through Supply'),
        ('OTHER', 'Standby & Technical Services'),
    ]

    schedule = models.ForeignKey(
        ContractSchedule,
        on_delete=models.CASCADE,
        related_name='line_items',
        verbose_name="Contract Schedule"
    )
    item_code = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name="Item / Service Code",
        help_text="Standard service SKU (e.g., TOOL-DP-500, SRV-PER-KM)"
    )
    description = models.CharField(
        max_length=255,
        verbose_name="Item Description"
    )
    service_category = models.CharField(
        max_length=30,
        choices=SERVICE_CATEGORY_CHOICES,
        default='DRILLING_TOOL',
        verbose_name="Service Category"
    )
    agreed_unit_rate = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Agreed Unit Rate"
    )
    max_authorized_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name="Maximum Authorized Quantity"
    )
    consumed_quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Consumed Quantity"
    )
    unit_of_measure = models.CharField(
        max_length=50,
        default='DAY',
        verbose_name="Unit of Measure"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Contract Schedule Item"
        verbose_name_plural = "Contract Schedule Items"
        ordering = ['item_code']
        unique_together = ('schedule', 'item_code')

    def __str__(self) -> str:
        return f"{self.item_code} - {self.description} (@ {self.agreed_unit_rate} / {self.unit_of_measure})"

    @property
    def remaining_quantity(self) -> Decimal:
        """
        Remaining quantity allowance before exhaustion.
        """
        max_q = self.max_authorized_quantity or Decimal('0.00')
        con_q = self.consumed_quantity or Decimal('0.00')
        return max(Decimal('0.00'), max_q - con_q).quantize(Decimal('0.01'))

    @property
    def is_exhausted(self) -> bool:
        """
        True when consumed quantity reaches or exceeds the authorized cap.
        """
        max_q = self.max_authorized_quantity or Decimal('0.00')
        con_q = self.consumed_quantity or Decimal('0.00')
        return con_q >= max_q

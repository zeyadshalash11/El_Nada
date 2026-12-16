from decimal import Decimal
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel


class Contractor(TimeStampedModel, AuditModel):
    """
    Subcontractor or construction firm executing project works.
    """
    company_name = models.CharField(
        max_length=200,
        verbose_name="Company Name"
    )
    commercial_registration = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name="Commercial Registration No."
    )
    tax_id = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Tax Card ID"
    )
    phone = models.CharField(
        max_length=50,
        verbose_name="Contact Phone"
    )
    contact_person = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Primary Contact Person"
    )
    balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Current Balance",
        help_text="Outstanding balance due to contractor (positive = payable to contractor)"
    )
    address = models.TextField(
        blank=True,
        verbose_name="Registered Address"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Contractor"
        verbose_name_plural = "Contractors"
        ordering = ['company_name']

    def __str__(self) -> str:
        return self.company_name


class WorkItem(TimeStampedModel, AuditModel):
    """
    Standardized bill of quantities (BOQ) work item or task.
    """
    class UnitOfMeasure(models.TextChoices):
        M2 = 'M2', 'm² (Square Meter)'
        M3 = 'M3', 'm³ (Cubic Meter)'
        LUMP_SUM = 'LUMP_SUM', 'Lump Sum (LS)'
        KG = 'KG', 'kg (Kilogram)'
        TON = 'TON', 'Ton'
        LINEAR_METER = 'ML', 'm.l (Linear Meter)'
        ITEM = 'ITEM', 'Item / Unit'

    item_code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Work Item Code",
        help_text="e.g. CONC-01, PLAST-03"
    )
    description = models.TextField(
        verbose_name="Specification / Description"
    )
    measurement_unit = models.CharField(
        max_length=20,
        choices=UnitOfMeasure.choices,
        default=UnitOfMeasure.M2,
        verbose_name="Measurement Unit"
    )
    default_unit_rate = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Default Unit Rate",
        help_text="Baseline unit cost in EGP"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Work Item"
        verbose_name_plural = "Work Items"
        ordering = ['item_code']

    def __str__(self) -> str:
        return f"{self.item_code} - {self.description[:50]}"


class ContractorExtract(TimeStampedModel, AuditModel):
    """
    Periodic contractor progress payment extract (interim valuation / certificate).
    """
    class ExtractStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        APPROVED = 'APPROVED', 'Approved'
        PAID = 'PAID', 'Paid'

    contractor = models.ForeignKey(
        Contractor,
        on_delete=models.PROTECT,
        related_name='extracts',
        verbose_name="Contractor"
    )
    project = models.ForeignKey(
        'real_estate.Project',
        on_delete=models.PROTECT,
        related_name='contractor_extracts',
        verbose_name="Project"
    )
    extract_number = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name="Extract No.",
        help_text="e.g. EXT-2026-001"
    )
    date = models.DateField(
        default=timezone.now,
        db_index=True,
        verbose_name="Extract Date"
    )
    gross_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Gross Work Amount",
        help_text="Total valuation of work completed before deductions"
    )
    retention_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('5.00'),
        verbose_name="Retention %",
        help_text="Percentage retained for defects liability (default 5%)"
    )
    retention_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Retention Amount"
    )
    advance_payment_deduction = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Advance Payment Deduction"
    )
    net_payable_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Net Payable Amount"
    )
    status = models.CharField(
        max_length=20,
        choices=ExtractStatus.choices,
        default=ExtractStatus.DRAFT,
        db_index=True,
        verbose_name="Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes / Remarks"
    )

    class Meta:
        verbose_name = "Contractor Extract"
        verbose_name_plural = "Contractor Extracts"
        ordering = ['-date', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['contractor', 'project', 'extract_number'],
                name='unique_contractor_project_extract'
            )
        ]
        indexes = [
            models.Index(fields=['status', 'date']),
        ]

    def __str__(self) -> str:
        return f"Extract #{self.extract_number} - {self.contractor.company_name} ({self.net_payable_amount:,.2f} EGP)"

    def calculate_totals(self) -> None:
        """
        Calculates retention amount and net payable amount.
        """
        if self.gross_amount:
            self.retention_amount = round(self.gross_amount * (self.retention_percentage / Decimal('100.00')), 2)
            self.net_payable_amount = self.gross_amount - self.retention_amount - (self.advance_payment_deduction or Decimal('0.00'))
        else:
            self.retention_amount = Decimal('0.00')
            self.net_payable_amount = Decimal('0.00')

    def save(self, *args, **kwargs) -> None:
        self.calculate_totals()
        super().save(*args, **kwargs)

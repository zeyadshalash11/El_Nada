from decimal import Decimal
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel


class Supplier(TimeStampedModel, AuditModel):
    """
    Vendor or materials supplier for construction and development projects.
    """
    name = models.CharField(
        max_length=200,
        verbose_name="Supplier Name"
    )
    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Supplier Code",
        help_text="e.g. SUP-CEM-01, SUP-STEEL-02"
    )
    contact_person = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Contact Person"
    )
    phone = models.CharField(
        max_length=50,
        verbose_name="Phone Number"
    )
    email = models.EmailField(
        blank=True,
        verbose_name="Email Address"
    )
    address = models.TextField(
        blank=True,
        verbose_name="Address / Warehouse"
    )
    tax_number = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Tax Card / Reg. No."
    )
    balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Current Balance",
        help_text="Outstanding balance due to supplier (positive = payable to supplier)"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Supplier"
        verbose_name_plural = "Suppliers"
        ordering = ['name']

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class PurchaseInvoice(TimeStampedModel, AuditModel):
    """
    Procurement billing invoice issued by materials supplier.
    """
    class PaymentStatus(models.TextChoices):
        UNPAID = 'UNPAID', 'Unpaid'
        PARTIALLY_PAID = 'PARTIALLY_PAID', 'Partially Paid'
        PAID = 'PAID', 'Paid'

    supplier = models.ForeignKey(
        Supplier,
        on_delete=models.PROTECT,
        related_name='invoices',
        verbose_name="Supplier"
    )
    project = models.ForeignKey(
        'real_estate.Project',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='purchase_invoices',
        verbose_name="Assigned Project",
        help_text="Optional project for direct job costing"
    )
    invoice_number = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name="Invoice Number",
        help_text="Supplier's original invoice or serial number"
    )
    date = models.DateField(
        default=timezone.now,
        db_index=True,
        verbose_name="Invoice Date"
    )
    due_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Due Date"
    )
    total_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Total Invoice Amount"
    )
    paid_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Paid Amount"
    )
    payment_status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
        db_index=True,
        verbose_name="Payment Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes / Materials Itemized"
    )

    class Meta:
        verbose_name = "Purchase Invoice"
        verbose_name_plural = "Purchase Invoices"
        ordering = ['-date', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['supplier', 'invoice_number'],
                name='unique_supplier_invoice'
            )
        ]
        indexes = [
            models.Index(fields=['payment_status', 'date']),
        ]

    def __str__(self) -> str:
        return f"Invoice #{self.invoice_number} - {self.supplier.name} ({self.total_amount:,.2f} EGP)"

    @property
    def remaining_balance(self) -> Decimal:
        return max(Decimal('0.00'), self.total_amount - self.paid_amount)

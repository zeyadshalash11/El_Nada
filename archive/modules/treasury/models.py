from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel, BranchAwareModel


class CashAccount(BranchAwareModel, TimeStampedModel, AuditModel):
    """
    Physical cash safe or cashier drawer assigned to a branch.
    """
    name = models.CharField(
        max_length=150,
        verbose_name="Cash Safe / Drawer Name"
    )
    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Safe Code",
        help_text="e.g. SAFE-HQ-01, SAFE-SALES-02"
    )
    current_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Current Balance"
    )
    custodian = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Custodian / Cashier"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Cash Safe / Account"
        verbose_name_plural = "Cash Safes & Accounts"
        ordering = ['branch', 'code']

    def __str__(self) -> str:
        return f"{self.code} - {self.name} ({self.current_balance:,.2f} EGP)"


class BankAccount(TimeStampedModel, AuditModel):
    """
    Corporate bank account held in commercial banks.
    """
    bank_name = models.CharField(
        max_length=150,
        verbose_name="Bank Name",
        help_text="e.g. Commercial International Bank (CIB), QNB, NBE"
    )
    account_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Account Title / Name"
    )
    account_number = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name="Account Number"
    )
    iban = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="IBAN"
    )
    swift_code = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="SWIFT / BIC"
    )
    current_balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Current Balance"
    )
    currency = models.CharField(
        max_length=10,
        default='EGP',
        verbose_name="Currency"
    )
    branch = models.ForeignKey(
        'core.Branch',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='bank_accounts',
        verbose_name="Assigned Branch"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Bank Account"
        verbose_name_plural = "Bank Accounts"
        ordering = ['bank_name', 'account_number']

    def __str__(self) -> str:
        return f"{self.bank_name} - {self.account_number} ({self.current_balance:,.2f} {self.currency})"


class PaymentVoucher(TimeStampedModel, AuditModel):
    """
    Cash-in (receipt) or cash-out (payment) voucher for safes and banks.
    """
    class VoucherType(models.TextChoices):
        RECEIPT = 'RECEIPT', 'Receipt (Cash-In)'
        PAYMENT = 'PAYMENT', 'Payment (Cash-Out)'

    class PaymentSource(models.TextChoices):
        CASH = 'CASH', 'Cash Safe / Drawer'
        BANK = 'BANK', 'Bank Account'

    voucher_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Voucher Number",
        help_text="e.g. VCH-REC-2026-001"
    )
    voucher_type = models.CharField(
        max_length=20,
        choices=VoucherType.choices,
        db_index=True,
        verbose_name="Voucher Type"
    )
    source = models.CharField(
        max_length=20,
        choices=PaymentSource.choices,
        db_index=True,
        verbose_name="Payment Source"
    )
    cash_account = models.ForeignKey(
        CashAccount,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='vouchers',
        verbose_name="Cash Safe"
    )
    bank_account = models.ForeignKey(
        BankAccount,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name='vouchers',
        verbose_name="Bank Account"
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Amount"
    )
    date = models.DateField(
        default=timezone.now,
        db_index=True,
        verbose_name="Voucher Date"
    )
    description = models.TextField(
        verbose_name="Description / Purpose"
    )
    related_party_reference = models.CharField(
        max_length=255,
        db_index=True,
        verbose_name="Related Party Reference",
        help_text="Client Name, Contractor, Supplier, or Internal Department"
    )
    is_posted = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Posted",
        help_text="Designates whether this transaction is finalized"
    )

    class Meta:
        verbose_name = "Payment Voucher"
        verbose_name_plural = "Payment Vouchers"
        ordering = ['-date', '-id']
        indexes = [
            models.Index(fields=['voucher_type', 'source', 'date']),
        ]

    def __str__(self) -> str:
        return f"{self.get_voucher_type_display()} #{self.voucher_number} - {self.amount:,.2f} EGP"

    def clean(self) -> None:
        super().clean()
        if self.source == self.PaymentSource.CASH and not self.cash_account:
            raise ValidationError({'cash_account': 'Cash Safe is required when source is CASH.'})
        if self.source == self.PaymentSource.BANK and not self.bank_account:
            raise ValidationError({'bank_account': 'Bank Account is required when source is BANK.'})


class Cheque(TimeStampedModel, AuditModel):
    """
    Commercial bank cheques (Receivable from clients or Payable to suppliers/contractors).
    """
    class ChequeType(models.TextChoices):
        RECEIVABLE = 'RECEIVABLE', 'Cheque Receivable'
        PAYABLE = 'PAYABLE', 'Cheque Payable'

    class ChequeStatus(models.TextChoices):
        IN_PORTFOLIO = 'IN_PORTFOLIO', 'In Portfolio'
        UNDER_COLLECTION = 'UNDER_COLLECTION', 'Under Collection'
        COLLECTED = 'COLLECTED', 'Collected / Cleared'
        BOUNCED = 'BOUNCED', 'Bounced / Rejected'

    cheque_number = models.CharField(
        max_length=100,
        db_index=True,
        verbose_name="Cheque Number"
    )
    bank_name = models.CharField(
        max_length=150,
        verbose_name="Drawee Bank Name"
    )
    due_date = models.DateField(
        db_index=True,
        verbose_name="Due Date"
    )
    issue_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Issue Date"
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Cheque Amount"
    )
    cheque_type = models.CharField(
        max_length=20,
        choices=ChequeType.choices,
        db_index=True,
        verbose_name="Cheque Type"
    )
    status = models.CharField(
        max_length=20,
        choices=ChequeStatus.choices,
        default=ChequeStatus.IN_PORTFOLIO,
        db_index=True,
        verbose_name="Cheque Status"
    )
    drawer_name = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="Drawer / Beneficiary Name",
        help_text="Name of issuer or beneficiary on the cheque"
    )
    bank_account = models.ForeignKey(
        BankAccount,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='cheques',
        verbose_name="Company Bank Account",
        help_text="Associated company bank account for clearing"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes / Observations"
    )

    class Meta:
        verbose_name = "Cheque"
        verbose_name_plural = "Cheques"
        ordering = ['due_date']
        indexes = [
            models.Index(fields=['cheque_type', 'status', 'due_date']),
        ]

    def __str__(self) -> str:
        return f"{self.get_cheque_type_display()} #{self.cheque_number} - {self.amount:,.2f} EGP (Due: {self.due_date})"

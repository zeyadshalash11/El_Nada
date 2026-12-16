from decimal import Decimal
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel, BranchAwareModel


class Project(BranchAwareModel, TimeStampedModel, AuditModel):
    """
    Real Estate Development Project containing buildings and sellable units.
    """
    name = models.CharField(
        max_length=200,
        verbose_name="Project Name"
    )
    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Project Code",
        help_text="Unique identifier for the project (e.g. PRJ-CAI-01)"
    )
    description = models.TextField(
        blank=True,
        verbose_name="Description"
    )
    location = models.CharField(
        max_length=255,
        verbose_name="Location / Address"
    )
    start_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Start Date"
    )
    expected_completion_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Expected Completion Date"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Project"
        verbose_name_plural = "Projects"
        ordering = ['code']
        indexes = [
            models.Index(fields=['code', 'is_active']),
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    @property
    def total_units_count(self) -> int:
        return Unit.objects.filter(building__project=self).count()


class Building(TimeStampedModel, AuditModel):
    """
    Building or tower within a real estate project.
    """
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name='buildings',
        verbose_name="Project"
    )
    building_number = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name="Building Number / Code",
        help_text="Code or number e.g. 'BLD-A' or 'Tower 1'"
    )
    name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Building Name"
    )
    total_floors = models.PositiveIntegerField(
        default=1,
        verbose_name="Total Floors"
    )
    description = models.TextField(
        blank=True,
        verbose_name="Description"
    )

    class Meta:
        verbose_name = "Building"
        verbose_name_plural = "Buildings"
        ordering = ['project', 'building_number']
        constraints = [
            models.UniqueConstraint(
                fields=['project', 'building_number'],
                name='unique_building_per_project'
            )
        ]

    def __str__(self) -> str:
        name_part = f" ({self.name})" if self.name else ""
        return f"{self.project.name} - {self.building_number}{name_part}"


class Unit(TimeStampedModel, AuditModel):
    """
    Individual sellable real estate unit (apartment, commercial shop, villa, etc.).
    """
    class UnitType(models.TextChoices):
        APARTMENT = 'APARTMENT', 'Apartment'
        COMMERCIAL = 'COMMERCIAL', 'Commercial'
        VILLA = 'VILLA', 'Villa'
        DUPLEX = 'DUPLEX', 'Duplex'
        PENTHOUSE = 'PENTHOUSE', 'Penthouse'

    class UnitStatus(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available'
        RESERVED = 'RESERVED', 'Reserved'
        SOLD = 'SOLD', 'Sold'

    building = models.ForeignKey(
        Building,
        on_delete=models.CASCADE,
        related_name='units',
        verbose_name="Building"
    )
    unit_code = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name="Unit Code",
        help_text="e.g. U-101, V-04"
    )
    floor = models.IntegerField(
        default=0,
        verbose_name="Floor Number",
        help_text="0 for Ground floor, negative for Basements"
    )
    unit_type = models.CharField(
        max_length=20,
        choices=UnitType.choices,
        default=UnitType.APARTMENT,
        verbose_name="Unit Type"
    )
    area = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Area (sqm)",
        help_text="Built area in square meters"
    )
    base_price = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Base Price",
        help_text="Total base sale price"
    )
    status = models.CharField(
        max_length=20,
        choices=UnitStatus.choices,
        default=UnitStatus.AVAILABLE,
        db_index=True,
        verbose_name="Status"
    )

    class Meta:
        verbose_name = "Unit"
        verbose_name_plural = "Units"
        ordering = ['building', 'floor', 'unit_code']
        constraints = [
            models.UniqueConstraint(
                fields=['building', 'unit_code'],
                name='unique_unit_per_building'
            )
        ]
        indexes = [
            models.Index(fields=['status', 'unit_type']),
        ]

    def __str__(self) -> str:
        return f"{self.building.building_number} - Unit {self.unit_code} ({self.get_status_display()})"


class UnitBooking(TimeStampedModel, AuditModel):
    """
    Contractual booking record reserving or purchasing a unit.
    """
    unit = models.OneToOneField(
        Unit,
        on_delete=models.PROTECT,
        related_name='booking',
        verbose_name="Unit"
    )
    client_name = models.CharField(
        max_length=200,
        verbose_name="Client Full Name"
    )
    national_id = models.CharField(
        max_length=50,
        db_index=True,
        verbose_name="National ID / Passport No."
    )
    phone = models.CharField(
        max_length=50,
        verbose_name="Contact Phone"
    )
    email = models.EmailField(
        blank=True,
        verbose_name="Contact Email"
    )
    booking_date = models.DateField(
        default=timezone.now,
        db_index=True,
        verbose_name="Booking Date"
    )
    total_contract_value = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Total Contract Value"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Booking Notes"
    )

    class Meta:
        verbose_name = "Unit Booking"
        verbose_name_plural = "Unit Bookings"
        ordering = ['-booking_date']

    def __str__(self) -> str:
        return f"Booking #{self.id} - {self.client_name} ({self.unit.unit_code})"

    @property
    def total_paid_amount(self) -> Decimal:
        paid = self.installments.filter(status='PAID').aggregate(
            total=models.Sum('amount')
        )['total']
        return paid or Decimal('0.00')

    @property
    def remaining_amount(self) -> Decimal:
        return max(Decimal('0.00'), self.total_contract_value - self.total_paid_amount)


class Installment(TimeStampedModel, AuditModel):
    """
    Financial installment schedule scheduled under a unit booking.
    """
    class InstallmentType(models.TextChoices):
        DOWN_PAYMENT = 'DOWN_PAYMENT', 'Down Payment'
        MONTHLY = 'MONTHLY', 'Monthly Installment'
        QUARTERLY = 'QUARTERLY', 'Quarterly Installment'
        DELIVERY = 'DELIVERY', 'Delivery / Handover'
        MAINTENANCE = 'MAINTENANCE', 'Maintenance Deposit'

    class InstallmentStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PAID = 'PAID', 'Paid'
        OVERDUE = 'OVERDUE', 'Overdue'

    booking = models.ForeignKey(
        UnitBooking,
        on_delete=models.CASCADE,
        related_name='installments',
        verbose_name="Unit Booking"
    )
    installment_type = models.CharField(
        max_length=20,
        choices=InstallmentType.choices,
        default=InstallmentType.MONTHLY,
        verbose_name="Installment Type"
    )
    due_date = models.DateField(
        db_index=True,
        verbose_name="Due Date"
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        verbose_name="Installment Amount"
    )
    paid_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Paid Amount"
    )
    status = models.CharField(
        max_length=20,
        choices=InstallmentStatus.choices,
        default=InstallmentStatus.PENDING,
        db_index=True,
        verbose_name="Status"
    )
    payment_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Actual Payment Date"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes"
    )

    class Meta:
        verbose_name = "Installment"
        verbose_name_plural = "Installments"
        ordering = ['due_date']
        indexes = [
            models.Index(fields=['status', 'due_date']),
        ]

    def __str__(self) -> str:
        return f"{self.get_installment_type_display()} - {self.amount} EGP (Due: {self.due_date})"

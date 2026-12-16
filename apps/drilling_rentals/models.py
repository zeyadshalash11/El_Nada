from datetime import timedelta
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import m2m_changed, post_save
from django.dispatch import receiver
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel


class DrillingTool(TimeStampedModel, AuditModel):
    """
    Serialized downhole drilling tubular or bottom hole assembly (BHA) asset.
    Tracks technical API specifications, fatigue hours, location, and certification status.
    """
    class ToolType(models.TextChoices):
        DRILL_PIPE = 'DRILL_PIPE', 'Drill Pipe (DP)'
        HWDP = 'HWDP', 'Heavy Weight Drill Pipe (HWDP)'
        DRILL_COLLAR = 'DRILL_COLLAR', 'Drill Collar (DC - Spiral / Slick)'
        STABILIZER = 'STABILIZER', 'Integral Blade Stabilizer'
        HOLE_OPENER = 'HOLE_OPENER', 'Hole Opener'
        ROLLER_REAMER = 'ROLLER_REAMER', 'Roller Reamer'
        CROSSOVER_SUB = 'CROSSOVER_SUB', 'Crossover Sub'
        OTHER = 'OTHER', 'Other Downhole Tool'

    class ToolStatus(models.TextChoices):
        AVAILABLE = 'AVAILABLE', 'Available in Yard'
        ON_RENT = 'ON_RENT', 'On Rig Rental'
        INSPECTION_DUE = 'INSPECTION_DUE', 'Inspection Due / Expired'
        MAINTENANCE = 'MAINTENANCE', 'In Maintenance / Thread Recut'
        DECOMMISSIONED = 'DECOMMISSIONED', 'Decommissioned / Condemned'

    serial_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Serial Number / Asset Tag",
        help_text="Unique asset stamp stamped on pin/box connection"
    )
    tool_type = models.CharField(
        max_length=50,
        choices=ToolType.choices,
        default=ToolType.DRILL_PIPE,
        verbose_name="Tool Classification"
    )
    description = models.CharField(
        max_length=255,
        blank=True,
        verbose_name="Description / Spec Summary"
    )
    api_connection = models.CharField(
        max_length=100,
        verbose_name="API Thread Connection",
        help_text="e.g. NC50 (4-1/2 IF), 4-1/2 FH, 6-5/8 REG, 7-5/8 REG"
    )
    grade = models.CharField(
        max_length=50,
        verbose_name="Steel / Material Grade",
        help_text="e.g. S-135, G-105, E-75, 4145H Mod"
    )
    outer_diameter = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        verbose_name="Outer Diameter (OD) [in]",
        help_text="Nominal OD in inches (e.g. 5.000, 6.500, 8.000)"
    )
    inner_diameter = models.DecimalField(
        max_digits=6,
        decimal_places=3,
        null=True,
        blank=True,
        verbose_name="Inner Diameter (ID) [in]",
        help_text="Internal diameter in inches (e.g. 2.812, 3.250)"
    )
    length_feet = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Length [ft]",
        help_text="Nominal joint length in feet (e.g. 31.50, 43.00)"
    )
    cumulative_drilling_hours = models.DecimalField(
        max_digits=10,
        decimal_places=1,
        default=Decimal('0.0'),
        verbose_name="Cumulative Rotating Hours",
        help_text="Total operational drilling / circulating hours logged"
    )
    status = models.CharField(
        max_length=30,
        choices=ToolStatus.choices,
        default=ToolStatus.AVAILABLE,
        db_index=True,
        verbose_name="Operational Status"
    )
    current_location = models.CharField(
        max_length=150,
        default="Cairo Free Zone Logistics Yard",
        verbose_name="Current Yard / Field Location"
    )
    inspection_expiry_date = models.DateField(
        null=True,
        blank=True,
        db_index=True,
        verbose_name="Inspection Expiry Date",
        help_text="Validity date of latest NDT/MPI inspection certificate"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Technical Notes"
    )

    class Meta:
        verbose_name = "Drilling Tool"
        verbose_name_plural = "Drilling Tools"
        ordering = ['serial_number']
        indexes = [
            models.Index(fields=['tool_type', 'status']),
            models.Index(fields=['serial_number', 'status']),
        ]

    def __str__(self) -> str:
        return f"{self.serial_number} - {self.get_tool_type_display()} ({self.api_connection})"

    @property
    def is_inspection_valid(self) -> bool:
        """Returns True if inspection certificate is on file and unexpired."""
        if not self.inspection_expiry_date:
            return False
        return self.inspection_expiry_date >= timezone.now().date()

    def clean(self):
        super().clean()
        if self.outer_diameter is not None and self.outer_diameter <= 0:
            raise ValidationError({'outer_diameter': "Nominal outer diameter must be positive."})
        if self.inner_diameter is not None and self.outer_diameter is not None and self.inner_diameter >= self.outer_diameter:
            raise ValidationError({'inner_diameter': "Inner diameter cannot be equal to or exceed outer diameter."})
        if self.cumulative_drilling_hours is not None and self.cumulative_drilling_hours < 0:
            raise ValidationError({'cumulative_drilling_hours': "Cumulative rotating hours cannot be negative."})


class RentalContract(TimeStampedModel, AuditModel):
    """
    Client drilling tubular rental contract with operator companies
    (e.g. GUPCO, Petrobel, Agiba, BAPETCO). Governs rig assignment,
    USD day rates, mobilization/demobilization charges, and contract duration.
    """
    class ContractStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft'
        ACTIVE = 'ACTIVE', 'Active / On-Hire'
        COMPLETED = 'COMPLETED', 'Completed / Off-Hire'
        SUSPENDED = 'SUSPENDED', 'Suspended / Standby'
        TERMINATED = 'TERMINATED', 'Early Terminated'

    contract_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Contract Number",
        help_text="Unique rental agreement reference (e.g. RNT-2026-GUPCO-01)"
    )
    client_name = models.CharField(
        max_length=150,
        db_index=True,
        verbose_name="Operator Client",
        help_text="Operator company name (e.g. GUPCO, Petrobel, Agiba, BAPETCO)"
    )
    rig_name = models.CharField(
        max_length=150,
        verbose_name="Drilling Rig Name",
        help_text="Assigned rig (e.g. EDC-54, SinoTharwa-12, El Qaher-1)"
    )
    well_name = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Well / Concession Name",
        help_text="e.g. Morgan Marine Well-14, Meleiha Field"
    )
    day_rate_usd = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name="Day Rate (USD)",
        help_text="Daily rental charge in USD"
    )
    mob_fee_usd = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Mobilization Fee (USD)",
        help_text="One-off mobilization charge to rig site in USD"
    )
    demob_fee_usd = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Demobilization Fee (USD)",
        help_text="One-off demobilization charge back to Free Zone yard in USD"
    )
    start_date = models.DateField(
        verbose_name="Contract Start Date",
        db_index=True
    )
    end_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Contract End Date (Estimated or Actual)"
    )
    status = models.CharField(
        max_length=30,
        choices=ContractStatus.choices,
        default=ContractStatus.DRAFT,
        db_index=True,
        verbose_name="Contract Status"
    )
    tools = models.ManyToManyField(
        DrillingTool,
        related_name='rental_contracts',
        blank=True,
        verbose_name="Allocated Drilling Tools"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Commercial & Operational Notes"
    )

    class Meta:
        verbose_name = "Rental Contract"
        verbose_name_plural = "Rental Contracts"
        ordering = ['-start_date', 'contract_number']

    def __str__(self) -> str:
        return f"{self.contract_number} | {self.client_name} - Rig: {self.rig_name}"

    @property
    def total_logistics_fees_usd(self) -> Decimal:
        """Returns sum of mobilization and demobilization charges."""
        return (self.mob_fee_usd or Decimal('0.00')) + (self.demob_fee_usd or Decimal('0.00'))

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': "Contract end date cannot precede start date."})
        if self.day_rate_usd is not None and self.day_rate_usd < 0:
            raise ValidationError({'day_rate_usd': "Day rate cannot be negative."})

    def calculate_rental_days(self, as_of_date=None) -> int:
        """
        Calculates total rental days between start_date and end_date
        (or current date / provided as_of_date if end_date is open).
        Inclusive day-rate calculation. If as_of_date is provided,
        caps calculation at min(end_date, as_of_date) if end_date exists.
        """
        if as_of_date is not None:
            target_end = min(self.end_date, as_of_date) if self.end_date else as_of_date
        else:
            target_end = self.end_date or timezone.now().date()
        if target_end < self.start_date:
            return 0
        return (target_end - self.start_date).days + 1

    def calculate_total_rental_cost(self, as_of_date=None) -> Decimal:
        """
        Calculates total contract billing in USD:
        (Rental Days * Day Rate USD) + Mobilization Fee + Demobilization Fee.
        """
        days = self.calculate_rental_days(as_of_date=as_of_date)
        daily_total = Decimal(days) * self.day_rate_usd
        return daily_total + self.mob_fee_usd + self.demob_fee_usd


class ToolInspectionCert(TimeStampedModel, AuditModel):
    """
    Non-Destructive Testing (NDT), Magnetic Particle (MPI), or Ultrasonic (UT)
    certification document issued by accredited inspection third-party agencies.
    """
    class InspectionType(models.TextChoices):
        NDT = 'NDT', 'Non-Destructive Testing (NDT Full Body)'
        MPI = 'MPI', 'Magnetic Particle Inspection (MPI - Connections)'
        ULTRASONIC = 'ULTRASONIC', 'Ultrasonic Thickness & Flaw (UT)'
        VISUAL = 'VISUAL', 'Visual & Dimensional Thread Profile'
        THREAD_GAUGING = 'THREAD_GAUGING', 'API Thread Profile Gauging'
        HARDNESS = 'HARDNESS', 'Hardness Testing'

    class CertResult(models.TextChoices):
        PASSED = 'PASSED', 'Passed (Class I / Field Ready)'
        CONDITIONAL = 'CONDITIONAL', 'Conditional Pass (Class II Wear)'
        FAILED = 'FAILED', 'Failed / Rejected (Condemned)'

    tool = models.ForeignKey(
        DrillingTool,
        on_delete=models.CASCADE,
        related_name='inspection_certificates',
        verbose_name="Inspected Drilling Tool"
    )
    certificate_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Certificate Number"
    )
    inspection_agency = models.CharField(
        max_length=150,
        verbose_name="Inspection Agency",
        help_text="e.g. Tuboscope / NOV, Baker Hughes, TUV Rheinland, Bureau Veritas, SGS"
    )
    inspection_type = models.CharField(
        max_length=50,
        choices=InspectionType.choices,
        default=InspectionType.NDT,
        verbose_name="Inspection Standard / Method"
    )
    test_date = models.DateField(
        verbose_name="Test Date"
    )
    expiry_date = models.DateField(
        verbose_name="Certificate Expiry Date",
        db_index=True
    )
    result = models.CharField(
        max_length=30,
        choices=CertResult.choices,
        default=CertResult.PASSED,
        verbose_name="Inspection Result"
    )
    certificate_file = models.FileField(
        upload_to='inspection_certs/',
        blank=True,
        null=True,
        verbose_name="Certificate PDF / Attachment"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Inspection Findings & Defect Log"
    )

    class Meta:
        verbose_name = "Tool Inspection Certificate"
        verbose_name_plural = "Tool Inspection Certificates"
        ordering = ['-test_date', 'certificate_number']

    def __str__(self) -> str:
        return f"{self.certificate_number} - {self.tool.serial_number} ({self.get_result_display()})"

    def clean(self):
        super().clean()
        if self.test_date and self.expiry_date and self.expiry_date <= self.test_date:
            raise ValidationError({'expiry_date': "Certificate expiry date must be strictly after test date."})

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Automatically update tool inspection expiry date if this cert is passed and has later expiry
        if self.result in [self.CertResult.PASSED, self.CertResult.CONDITIONAL]:
            if not self.tool.inspection_expiry_date or self.expiry_date > self.tool.inspection_expiry_date:
                self.tool.inspection_expiry_date = self.expiry_date
                if self.tool.status == DrillingTool.ToolStatus.INSPECTION_DUE:
                    self.tool.status = DrillingTool.ToolStatus.AVAILABLE
                self.tool.save(update_fields=['inspection_expiry_date', 'status'])
        elif self.result == self.CertResult.FAILED:
            tool_updated = False
            update_fields = []
            if self.tool.status == DrillingTool.ToolStatus.AVAILABLE:
                self.tool.status = DrillingTool.ToolStatus.INSPECTION_DUE
                update_fields.append('status')
                tool_updated = True
            if self.tool.inspection_expiry_date and self.tool.inspection_expiry_date >= self.test_date:
                self.tool.inspection_expiry_date = self.test_date - timedelta(days=1)
                update_fields.append('inspection_expiry_date')
                tool_updated = True
            if tool_updated:
                self.tool.save(update_fields=update_fields)


class MobilizationTicket(TimeStampedModel, AuditModel):
    """
    Physical equipment dispatch and return ticket between Cairo / Free Zone Hub
    and remote rig sites. Records driver, commercial plate, and receiving engineer signoff.
    """
    class TicketStatus(models.TextChoices):
        PREPARED = 'PREPARED', 'Prepared / Staging at Yard'
        IN_TRANSIT = 'IN_TRANSIT', 'In Transit to Rig Site'
        DELIVERED = 'DELIVERED', 'Delivered & Accepted at Rig'
        RETURNED = 'RETURNED', 'Demobilized & Returned to Yard'
        CANCELLED = 'CANCELLED', 'Cancelled'

    ticket_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Ticket Number",
        help_text="e.g. MOB-2026-081"
    )
    contract = models.ForeignKey(
        RentalContract,
        on_delete=models.CASCADE,
        related_name='mobilization_tickets',
        verbose_name="Associated Rental Contract"
    )
    origin = models.CharField(
        max_length=150,
        default="Cairo Free Zone Logistics Hub",
        verbose_name="Origin Dispatch Point"
    )
    destination = models.CharField(
        max_length=150,
        verbose_name="Destination Rig / Field Yard",
        help_text="e.g. Rig EDC-54 (Morgan Field, Gulf of Suez)"
    )
    dispatch_date = models.DateTimeField(
        default=timezone.now,
        verbose_name="Dispatch Date & Time"
    )
    driver_name = models.CharField(
        max_length=150,
        verbose_name="Truck Driver Name"
    )
    driver_phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Driver Phone"
    )
    truck_plate = models.CharField(
        max_length=50,
        verbose_name="Truck / Lowboy Plate Number"
    )
    receiving_engineer = models.CharField(
        max_length=150,
        verbose_name="Receiving Engineer / Company Man",
        help_text="Rig site engineer accepting tubular strings"
    )
    status = models.CharField(
        max_length=30,
        choices=TicketStatus.choices,
        default=TicketStatus.PREPARED,
        db_index=True,
        verbose_name="Ticket Status"
    )
    tools = models.ManyToManyField(
        DrillingTool,
        related_name='mobilization_tickets',
        blank=True,
        verbose_name="Dispatched Drilling Tools"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Dispatch Instructions / Condition Log"
    )

    class Meta:
        verbose_name = "Mobilization Ticket"
        verbose_name_plural = "Mobilization Tickets"
        ordering = ['-dispatch_date', 'ticket_number']

    def __str__(self) -> str:
        return f"{self.ticket_number} -> {self.destination} ({self.get_status_display()})"

    def sync_tool_statuses(self):
        """
        Synchronizes allocated drilling tools' location and operational status
        based on this mobilization ticket's status.
        """
        if self.pk and self.status in [self.TicketStatus.IN_TRANSIT, self.TicketStatus.DELIVERED]:
            for tool in self.tools.all():
                if tool.status != DrillingTool.ToolStatus.ON_RENT or tool.current_location != self.destination:
                    tool.status = DrillingTool.ToolStatus.ON_RENT
                    tool.current_location = self.destination
                    tool.save(update_fields=['status', 'current_location'])
        elif self.pk and self.status == self.TicketStatus.RETURNED:
            for tool in self.tools.all():
                new_status = DrillingTool.ToolStatus.AVAILABLE if tool.is_inspection_valid else DrillingTool.ToolStatus.INSPECTION_DUE
                if tool.status != new_status or tool.current_location != self.origin:
                    tool.status = new_status
                    tool.current_location = self.origin
                    tool.save(update_fields=['status', 'current_location'])


@receiver(post_save, sender=MobilizationTicket)
def mobilization_ticket_post_save(sender, instance, **kwargs):
    instance.sync_tool_statuses()


@receiver(m2m_changed, sender=MobilizationTicket.tools.through)
def mobilization_ticket_tools_changed(sender, instance, action, **kwargs):
    if action in ['post_add', 'post_remove', 'post_clear']:
        instance.sync_tool_statuses()

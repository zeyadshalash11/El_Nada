from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel


class FreeZoneShipment(TimeStampedModel, AuditModel):
    """
    Bonded maritime / air cargo shipment arriving at Egyptian commercial ports
    and cleared under Egyptian Free Zone Law No. 72 of 2017 into the
    Al Nada Oil Services Cairo Free Zone Logistics Hub.
    """
    class PortOfEntry(models.TextChoices):
        ALEXANDRIA = 'ALEXANDRIA', 'Alexandria Port'
        PORT_SAID = 'PORT_SAID', 'Port Said Port'
        AIN_SOKHNA = 'AIN_SOKHNA', 'Ain Sokhna Port'
        SUEZ = 'SUEZ', 'Suez Port'
        DEKHEILA = 'DEKHEILA', 'El Dekheila Port'
        DAMIENTTA = 'DAMIENTTA', 'Damietta Port'
        CAIRO_AIRPORT = 'CAIRO_AIRPORT', 'Cairo International Airport Cargo'
        OTHER = 'OTHER', 'Other Egyptian Port'

    class ShipmentStatus(models.TextChoices):
        PENDING_ARRIVAL = 'PENDING_ARRIVAL', 'Pending Sea Arrival'
        PORT_CUSTOMS_HOLD = 'PORT_CUSTOMS_HOLD', 'At Port - Customs Inspection'
        INSPECTION_IN_PROGRESS = 'INSPECTION_IN_PROGRESS', 'Bonded Inspection in Progress'
        CLEARED_TO_FREE_ZONE = 'CLEARED_TO_FREE_ZONE', 'Cleared to Cairo Free Zone Yard'
        TRANSFERRED_TO_RIG = 'TRANSFERRED_TO_RIG', 'Transferred to Rig Site'
        CLOSED = 'CLOSED', 'Customs File Closed'

    bill_of_lading = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Bill of Lading (B/L) / AWB",
        help_text="Maritime Bill of Lading or Air Waybill number"
    )
    customs_declaration_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Free Zone Customs Declaration #",
        help_text="Official Egyptian Customs declaration under Law No. 72 of 2017"
    )
    port_of_entry = models.CharField(
        max_length=50,
        choices=PortOfEntry.choices,
        default=PortOfEntry.ALEXANDRIA,
        verbose_name="Port of Entry"
    )
    container_number = models.CharField(
        max_length=100,
        verbose_name="Container / Manifest Number",
        help_text="e.g. MSKU9041285 / 40ft High Cube or Breakbulk"
    )
    shipper = models.CharField(
        max_length=150,
        verbose_name="Shipper / Global Supplier",
        help_text="e.g. Vallourec Tubulars, Baker Hughes, NOV, Cameron"
    )
    consignee = models.CharField(
        max_length=150,
        default="Al Nada Oil Services Free Zone",
        verbose_name="Consignee Entity"
    )
    goods_description = models.TextField(
        verbose_name="Cargo Description",
        help_text="Itemized tubulars, wellhead assemblies, or expendables"
    )
    declared_value_usd = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Declared Value (USD)",
        help_text="Invoice / bonded customs declared value"
    )
    customs_law_reference = models.CharField(
        max_length=150,
        default="Egyptian Free Zone Law No. 72 of 2017",
        verbose_name="Customs Statutory Exemption Reference"
    )
    arrival_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Port Arrival Date"
    )
    clearance_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Free Zone Clearance Date"
    )
    status = models.CharField(
        max_length=35,
        choices=ShipmentStatus.choices,
        default=ShipmentStatus.PENDING_ARRIVAL,
        db_index=True,
        verbose_name="Customs & Logistics Status"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Customs Inspector & Clearance Notes"
    )

    class Meta:
        verbose_name = "Free Zone Shipment"
        verbose_name_plural = "Free Zone Shipments"
        ordering = ['-arrival_date', 'bill_of_lading']
        indexes = [
            models.Index(fields=['port_of_entry', 'status']),
        ]

    def __str__(self) -> str:
        return f"B/L {self.bill_of_lading} - {self.get_port_of_entry_display()} ({self.get_status_display()})"

    def clean(self):
        super().clean()
        if self.declared_value_usd is not None and self.declared_value_usd < 0:
            raise ValidationError({'declared_value_usd': "Declared customs value cannot be negative."})
        if self.arrival_date and self.clearance_date and self.clearance_date < self.arrival_date:
            raise ValidationError({'clearance_date': "Clearance date cannot precede port arrival date."})

    def save(self, *args, **kwargs):
        if self.status == self.ShipmentStatus.CLEARED_TO_FREE_ZONE and not self.clearance_date:
            self.clearance_date = timezone.now().date()
        super().save(*args, **kwargs)


class DispatchManifest(TimeStampedModel, AuditModel):
    """
    Overland transport manifest for heavy oilfield cargo, drill tubulars,
    and equipment dispatched across Egyptian oil provinces (Western Desert,
    Gulf of Suez, Sinai, Mediterranean). Includes military / police transit permits.
    """
    class DestinationRegion(models.TextChoices):
        WESTERN_DESERT = 'WESTERN_DESERT', 'Western Desert (Meleiha, BED, Abu Gharadig)'
        GULF_OF_SUEZ = 'GULF_OF_SUEZ', 'Gulf of Suez (Ras Ghareb, Ras Shukheir, Morgan)'
        SINAI = 'SINAI', 'Sinai Peninsula (Belayim, Abu Rudeis)'
        MEDITERRANEAN = 'MEDITERRANEAN', 'Mediterranean Coast / Offshore Supply Bases'
        DELTA = 'DELTA', 'Nile Delta Concessions'
        UPPER_EGYPT = 'UPPER_EGYPT', 'Upper Egypt / Kom Ombo'

    class ManifestStatus(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft Manifest'
        PERMIT_APPROVED = 'PERMIT_APPROVED', 'Transit Permit Approved'
        DISPATCHED = 'DISPATCHED', 'Dispatched / In Route'
        ARRIVED = 'ARRIVED', 'Arrived & Received at Rig'
        CANCELLED = 'CANCELLED', 'Cancelled'

    manifest_number = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Manifest Number",
        help_text="e.g. MNF-2026-WD-014"
    )
    carrier_name = models.CharField(
        max_length=150,
        verbose_name="Heavy Transport Carrier / Fleet",
        help_text="Logistics carrier or Al Nada transport fleet"
    )
    destination_region = models.CharField(
        max_length=50,
        choices=DestinationRegion.choices,
        default=DestinationRegion.GULF_OF_SUEZ,
        db_index=True,
        verbose_name="Destination Oil Province / Region"
    )
    destination_field = models.CharField(
        max_length=150,
        verbose_name="Rig / Field Destination",
        help_text="e.g. Rig EDC-54 (Morgan Field), SinoTharwa-12 (Port Said Marine Base)"
    )
    transit_permit_number = models.CharField(
        max_length=100,
        verbose_name="Transit Permit Clearance #",
        help_text="Ministry of Petroleum & Police Security Transit Permit"
    )
    driver_name = models.CharField(
        max_length=150,
        verbose_name="Driver Name"
    )
    driver_phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Driver Phone"
    )
    driver_license = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Driver License / National ID"
    )
    vehicle_plate = models.CharField(
        max_length=50,
        verbose_name="Truck / Lowboy Plate Number"
    )
    shipment = models.ForeignKey(
        FreeZoneShipment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='dispatch_manifests',
        verbose_name="Associated Free Zone Shipment"
    )
    departure_time = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Departure Date & Time"
    )
    estimated_arrival_time = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Estimated Arrival Time"
    )
    actual_arrival_time = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Actual Arrival Time"
    )
    status = models.CharField(
        max_length=30,
        choices=ManifestStatus.choices,
        default=ManifestStatus.DRAFT,
        db_index=True,
        verbose_name="Manifest Status"
    )
    cargo_summary = models.TextField(
        blank=True,
        verbose_name="Cargo Description / Itemized Summary"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Security Escort & Route Notes"
    )

    class Meta:
        verbose_name = "Dispatch Manifest"
        verbose_name_plural = "Dispatch Manifests"
        ordering = ['-departure_time', 'manifest_number']

    def __str__(self) -> str:
        return f"{self.manifest_number} -> {self.destination_field} ({self.get_destination_region_display()})"

    def clean(self):
        super().clean()
        if self.departure_time and self.estimated_arrival_time and self.estimated_arrival_time < self.departure_time:
            raise ValidationError({'estimated_arrival_time': "Estimated arrival cannot precede departure time."})
        if self.departure_time and self.actual_arrival_time and self.actual_arrival_time < self.departure_time:
            raise ValidationError({'actual_arrival_time': "Actual arrival cannot precede departure time."})

    def save(self, *args, **kwargs):
        if self.status == self.ManifestStatus.DISPATCHED and not self.departure_time:
            self.departure_time = timezone.now()
        elif self.status == self.ManifestStatus.ARRIVED and not self.actual_arrival_time:
            self.actual_arrival_time = timezone.now()
        super().save(*args, **kwargs)


class Driver(TimeStampedModel, AuditModel):
    """
    Certified heavy transport driver or field vehicle operator.
    """
    name = models.CharField(
        max_length=150,
        verbose_name="Driver Full Name"
    )
    phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Phone Number"
    )
    national_id = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="National ID Number"
    )
    license_number = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Driving License #"
    )
    carrier_company = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Carrier / Transport Company",
        help_text="e.g. Al Nada Fleet, PetroTransport, Nile Heavy Transport"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Is Active"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes"
    )

    class Meta:
        verbose_name = "Driver"
        verbose_name_plural = "Drivers"
        ordering = ['name']

    def __str__(self) -> str:
        return f"{self.name} ({self.phone or 'No phone'})"


class Vehicle(TimeStampedModel, AuditModel):
    """
    Heavy transport truck, water/crude oil tanker, or mobile field equipment.
    """
    class VehicleType(models.TextChoices):
        FLATBED = 'FLATBED', 'Heavy Flatbed Truck'
        LOWBED_TRAILER = 'LOWBED_TRAILER', 'Heavy Equipment Lowbed Trailer'
        CRUDE_OIL_TANKER = 'CRUDE_OIL_TANKER', 'Crude Oil Tanker'
        WATER_TANKER = 'WATER_TANKER', 'Water Tanker (Potable / Industrial)'
        MOBILE_CRANE = 'MOBILE_CRANE', 'Mobile Rig Crane'
        CREW_PICKUP = 'CREW_PICKUP', 'Field Crew Pickup (4x4)'
        OTHER = 'OTHER', 'Other Heavy Equipment'

    plate_number = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="License Plate Number",
        help_text="e.g. أ ب ج 1234 or EGY-7892"
    )
    vehicle_type = models.CharField(
        max_length=50,
        choices=VehicleType.choices,
        default=VehicleType.FLATBED,
        verbose_name="Vehicle / Equipment Type"
    )
    carrier_company = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Carrier / Fleet Owner"
    )
    capacity = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Capacity / Rating",
        help_text="e.g. 50 Tons, 30 m³, 70 BBL"
    )
    assigned_driver = models.ForeignKey(
        Driver,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_vehicles',
        verbose_name="Assigned Primary Driver"
    )
    is_active = models.BooleanField(
        default=True,
        verbose_name="Is Active"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Notes"
    )

    class Meta:
        verbose_name = "Vehicle / Truck"
        verbose_name_plural = "Vehicles & Fleet"
        ordering = ['plate_number']

    def __str__(self) -> str:
        return f"{self.plate_number} - {self.get_vehicle_type_display()}"


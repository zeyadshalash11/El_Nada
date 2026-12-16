from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from apps.core.models import TimeStampedModel, AuditModel, Branch


class ItemCategory(TimeStampedModel, AuditModel):
    """
    Categorical grouping for oilfield inventory and general store supplies
    (e.g., Wellhead & Valves, Mud Pump Spares, Lubricants & Chemicals, Pipe & Flanges, Consumables & PPE).
    """
    name = models.CharField(
        max_length=150,
        unique=True,
        db_index=True,
        verbose_name="Category Name"
    )
    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        verbose_name="Category Code",
        help_text="Short unique identifier (e.g., WH_VALVES, MUD_PUMP, LUBRICANTS)"
    )
    description = models.TextField(
        blank=True,
        verbose_name="Description / Scope"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )

    class Meta:
        verbose_name = "Item Category"
        verbose_name_plural = "Item Categories"
        ordering = ['name']

    def __str__(self) -> str:
        return self.name


class InventoryItem(TimeStampedModel, AuditModel):
    """
    Catalogued inventory item, spare part, chemical, or consumable stocked
    across Al Nada Oil Free Zone yards and warehouses.
    """
    class UnitOfMeasure(models.TextChoices):
        PIECE = 'PIECE', 'Piece (PC)'
        DRUM = 'DRUM', 'Drum (55 Gal / 208L)'
        PAIL = 'PAIL', 'Pail (5 Gal / 20L)'
        METER = 'METER', 'Meter (M)'
        SET = 'SET', 'Set (SET)'

    class Currency(models.TextChoices):
        USD = 'USD', 'USD ($)'
        EGP = 'EGP', 'EGP (E£)'

    item_code = models.CharField(
        max_length=100,
        unique=True,
        db_index=True,
        verbose_name="Item Code / SKU",
        help_text="Unique inventory SKU (e.g. WH-VLV-10K-01)"
    )
    name = models.CharField(
        max_length=200,
        db_index=True,
        verbose_name="Item Name"
    )
    category = models.ForeignKey(
        ItemCategory,
        on_delete=models.PROTECT,
        related_name='items',
        verbose_name="Item Category"
    )
    part_number = models.CharField(
        max_length=100,
        blank=True,
        db_index=True,
        verbose_name="Part / Catalog Number",
        help_text="OEM or manufacturer catalog number"
    )
    manufacturer = models.CharField(
        max_length=150,
        blank=True,
        verbose_name="Manufacturer / Brand",
        help_text="e.g. Cameron, NOV, Bestolife, Jet-Lube, FMC"
    )
    unit_of_measure = models.CharField(
        max_length=20,
        choices=UnitOfMeasure.choices,
        default=UnitOfMeasure.PIECE,
        verbose_name="Unit of Measure"
    )
    minimum_reorder_level = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('5.00'),
        verbose_name="Minimum Reorder Level",
        help_text="Threshold below which inventory triggers reorder alerts"
    )
    unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Unit Cost"
    )
    currency = models.CharField(
        max_length=10,
        choices=Currency.choices,
        default=Currency.USD,
        verbose_name="Cost Currency"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active"
    )
    description = models.TextField(
        blank=True,
        verbose_name="Technical Specifications & Notes"
    )

    class Meta:
        verbose_name = "Inventory Item"
        verbose_name_plural = "Inventory Items"
        ordering = ['category', 'item_code']
        indexes = [
            models.Index(fields=['category', 'is_active']),
            models.Index(fields=['item_code', 'is_active']),
        ]

    def __str__(self) -> str:
        return f"{self.item_code} - {self.name}"

    def clean(self):
        super().clean()
        errors = {}
        if self.unit_cost is not None and self.unit_cost < Decimal('0.00'):
            errors['unit_cost'] = "Unit cost cannot be negative."
        if self.minimum_reorder_level is not None and self.minimum_reorder_level < Decimal('0.00'):
            errors['minimum_reorder_level'] = "Minimum reorder level cannot be negative."
        if errors:
            raise ValidationError(errors)

    @property
    def total_stock(self) -> Decimal:
        """Returns total quantity on hand across all branches/yards."""
        if hasattr(self, '_prefetched_objects_cache') and 'warehouse_stocks' in self._prefetched_objects_cache:
            return sum((ws.quantity_on_hand for ws in self.warehouse_stocks.all()), Decimal('0.00'))
        val = self.warehouse_stocks.aggregate(total=models.Sum('quantity_on_hand'))['total']
        return val or Decimal('0.00')

    @property
    def is_low_stock(self) -> bool:
        """Flags whether current total stock is at or below reorder threshold."""
        return self.total_stock <= self.minimum_reorder_level

    def get_stock_at_branch(self, branch):
        """Returns WarehouseStock object for the given branch/yard, or None."""
        if not branch:
            return None
        branch_id = branch.pk if hasattr(branch, 'pk') else branch
        if hasattr(self, '_prefetched_objects_cache') and 'warehouse_stocks' in self._prefetched_objects_cache:
            for ws in self.warehouse_stocks.all():
                if ws.branch_id == branch_id:
                    return ws
            return None
        return self.warehouse_stocks.filter(branch_id=branch_id).first()


class WarehouseStock(TimeStampedModel, AuditModel):
    """
    Tracks inventory quantities physically stationed in specific yards or warehouses
    (e.g., Cairo HQ Warehouse, Cairo Free Zone Bonded Yard).
    """
    inventory_item = models.ForeignKey(
        InventoryItem,
        on_delete=models.CASCADE,
        related_name='warehouse_stocks',
        verbose_name="Inventory Item"
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.CASCADE,
        related_name='warehouse_stocks',
        verbose_name="Branch / Yard Location"
    )
    quantity_on_hand = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        verbose_name="Quantity on Hand"
    )
    bin_location = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Bin / Shelf / Yard Bay Location",
        help_text="e.g. Rack B-04 / Bay 2, Shelf 3"
    )
    last_restock_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Last Restock Date"
    )

    class Meta:
        verbose_name = "Warehouse Stock"
        verbose_name_plural = "Warehouse Stocks"
        ordering = ['inventory_item', 'branch']
        unique_together = ('inventory_item', 'branch')
        indexes = [
            models.Index(fields=['inventory_item', 'branch']),
        ]

    def __str__(self) -> str:
        return f"{self.inventory_item.item_code} @ {self.branch.code}: {self.quantity_on_hand} {self.inventory_item.unit_of_measure}"

    def clean(self):
        super().clean()
        if self.quantity_on_hand is not None and self.quantity_on_hand < Decimal('0.00'):
            raise ValidationError({'quantity_on_hand': "Quantity on hand cannot be negative."})

    @property
    def is_low_stock(self) -> bool:
        """Checks if stock at this location is at or below the item reorder level."""
        return self.quantity_on_hand <= self.inventory_item.minimum_reorder_level


class StockMovement(TimeStampedModel, AuditModel):
    """
    Audit log of inventory transactions: stock in (restocking/vendor receipt),
    stock out (field rig issuance), yard-to-yard transfers, or audit adjustments.
    """
    class MovementType(models.TextChoices):
        STOCK_IN = 'STOCK_IN', 'Stock In / Restock'
        STOCK_OUT = 'STOCK_OUT', 'Stock Out / Issuance'
        TRANSFER = 'TRANSFER', 'Yard-to-Yard Transfer'
        ADJUSTMENT = 'ADJUSTMENT', 'Stock Adjustment'

    movement_type = models.CharField(
        max_length=20,
        choices=MovementType.choices,
        db_index=True,
        verbose_name="Movement Type"
    )
    inventory_item = models.ForeignKey(
        InventoryItem,
        on_delete=models.PROTECT,
        related_name='movements',
        verbose_name="Inventory Item"
    )
    source_branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='stock_movements_out',
        verbose_name="Source Yard / Warehouse"
    )
    destination_branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='stock_movements_in',
        verbose_name="Destination Yard / Warehouse"
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        verbose_name="Quantity"
    )
    reference_number = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="Reference Ticket / PO / Manifest #",
        help_text="e.g. PO-2026-081, MOB-2026-082, TRF-2026-003"
    )
    movement_date = models.DateTimeField(
        default=timezone.now,
        verbose_name="Movement Date & Time"
    )
    notes = models.TextField(
        blank=True,
        verbose_name="Movement Notes / Remarks"
    )

    class Meta:
        verbose_name = "Stock Movement"
        verbose_name_plural = "Stock Movements"
        ordering = ['-movement_date', '-created_at']

    def __str__(self) -> str:
        return f"{self.get_movement_type_display()} - {self.inventory_item.item_code} ({self.quantity} {self.inventory_item.unit_of_measure})"

    def clean(self):
        super().clean()
        if self.quantity is not None and self.quantity <= Decimal('0.00'):
            raise ValidationError({'quantity': "Movement quantity must be greater than zero."})

        # Immutability check on existing ledger records: posted movements cannot have core ledger fields altered
        if self.pk:
            orig = StockMovement.objects.filter(pk=self.pk).first()
            if orig:
                if orig.movement_type != self.movement_type:
                    raise ValidationError({'movement_type': "Movement type cannot be altered on a posted ledger transaction."})
                if orig.inventory_item_id != self.inventory_item_id:
                    raise ValidationError({'inventory_item': "Inventory item cannot be altered on a posted ledger transaction."})
                if orig.source_branch_id != self.source_branch_id:
                    raise ValidationError({'source_branch': "Source branch cannot be altered on a posted ledger transaction."})
                if orig.destination_branch_id != self.destination_branch_id:
                    raise ValidationError({'destination_branch': "Destination branch cannot be altered on a posted ledger transaction."})
                if orig.quantity != self.quantity:
                    raise ValidationError({'quantity': "Quantity cannot be altered on a posted ledger transaction."})

        if self.movement_type == self.MovementType.TRANSFER:
            if not self.source_branch:
                raise ValidationError({'source_branch': "Source yard/branch is required for yard-to-yard transfer."})
            if not self.destination_branch:
                raise ValidationError({'destination_branch': "Destination yard/branch is required for yard-to-yard transfer."})
            if self.source_branch == self.destination_branch:
                raise ValidationError({'destination_branch': "Source and destination yards cannot be identical."})
            if not self.pk and self.inventory_item_id and self.source_branch_id and self.quantity is not None:
                src_stock = WarehouseStock.objects.filter(
                    inventory_item=self.inventory_item,
                    branch=self.source_branch
                ).first()
                available = src_stock.quantity_on_hand if src_stock else Decimal('0.00')
                if available < self.quantity:
                    raise ValidationError({'quantity': f"Insufficient stock at {self.source_branch.name}. Available: {available}, Requested: {self.quantity}."})

        elif self.movement_type == self.MovementType.STOCK_OUT:
            if not self.source_branch:
                raise ValidationError({'source_branch': "Source yard/branch is required for stock out."})
            if not self.pk and self.inventory_item_id and self.source_branch_id and self.quantity is not None:
                src_stock = WarehouseStock.objects.filter(
                    inventory_item=self.inventory_item,
                    branch=self.source_branch
                ).first()
                available = src_stock.quantity_on_hand if src_stock else Decimal('0.00')
                if available < self.quantity:
                    raise ValidationError({'quantity': f"Insufficient stock at {self.source_branch.name}. Available: {available}, Requested: {self.quantity}."})

        elif self.movement_type == self.MovementType.STOCK_IN:
            if not self.destination_branch:
                raise ValidationError({'destination_branch': "Destination yard/branch is required for stock in."})

        elif self.movement_type == self.MovementType.ADJUSTMENT:
            if not self.destination_branch and not self.source_branch:
                raise ValidationError("Either source or destination yard must be specified for inventory adjustment.")
            if self.source_branch and not self.destination_branch and self.quantity is not None and not self.pk:
                src_stock = WarehouseStock.objects.filter(
                    inventory_item=self.inventory_item,
                    branch=self.source_branch
                ).first()
                available = src_stock.quantity_on_hand if src_stock else Decimal('0.00')
                if available < self.quantity:
                    raise ValidationError({'quantity': f"Cannot adjust down by {self.quantity}. Only {available} available at {self.source_branch.name}."})

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        self.full_clean()
        with transaction.atomic():
            super().save(*args, **kwargs)
            if is_new:
                self.apply_movement()

    def apply_movement(self):
        """
        Updates WarehouseStock quantities for affected branch(es) upon movement recording.
        Uses select_for_update to guard against concurrency race conditions.
        """
        now_date = self.movement_date.date() if self.movement_date else timezone.now().date()

        if self.movement_type == self.MovementType.STOCK_IN:
            stock, _ = WarehouseStock.objects.select_for_update().get_or_create(
                inventory_item=self.inventory_item,
                branch=self.destination_branch,
                defaults={'quantity_on_hand': Decimal('0.00')}
            )
            stock.quantity_on_hand = stock.quantity_on_hand + self.quantity
            stock.last_restock_date = now_date
            stock.save(update_fields=['quantity_on_hand', 'last_restock_date'])

        elif self.movement_type == self.MovementType.STOCK_OUT:
            stock, _ = WarehouseStock.objects.select_for_update().get_or_create(
                inventory_item=self.inventory_item,
                branch=self.source_branch,
                defaults={'quantity_on_hand': Decimal('0.00')}
            )
            if stock.quantity_on_hand < self.quantity:
                raise ValidationError(f"Insufficient stock for {self.inventory_item.item_code} at {self.source_branch.name}. Available: {stock.quantity_on_hand}, Requested: {self.quantity}.")
            stock.quantity_on_hand = stock.quantity_on_hand - self.quantity
            stock.save(update_fields=['quantity_on_hand'])

        elif self.movement_type == self.MovementType.TRANSFER:
            src_stock, _ = WarehouseStock.objects.select_for_update().get_or_create(
                inventory_item=self.inventory_item,
                branch=self.source_branch,
                defaults={'quantity_on_hand': Decimal('0.00')}
            )
            if src_stock.quantity_on_hand < self.quantity:
                raise ValidationError(f"Insufficient stock for {self.inventory_item.item_code} at {self.source_branch.name}. Available: {src_stock.quantity_on_hand}, Requested: {self.quantity}.")
            dest_stock, _ = WarehouseStock.objects.select_for_update().get_or_create(
                inventory_item=self.inventory_item,
                branch=self.destination_branch,
                defaults={'quantity_on_hand': Decimal('0.00')}
            )
            src_stock.quantity_on_hand = src_stock.quantity_on_hand - self.quantity
            dest_stock.quantity_on_hand = dest_stock.quantity_on_hand + self.quantity
            dest_stock.last_restock_date = now_date
            src_stock.save(update_fields=['quantity_on_hand'])
            dest_stock.save(update_fields=['quantity_on_hand', 'last_restock_date'])

        elif self.movement_type == self.MovementType.ADJUSTMENT:
            target_branch = self.destination_branch or self.source_branch
            stock, _ = WarehouseStock.objects.select_for_update().get_or_create(
                inventory_item=self.inventory_item,
                branch=target_branch,
                defaults={'quantity_on_hand': Decimal('0.00')}
            )
            if self.destination_branch:
                stock.quantity_on_hand = stock.quantity_on_hand + self.quantity
                stock.last_restock_date = now_date
                stock.save(update_fields=['quantity_on_hand', 'last_restock_date'])
            else:
                if stock.quantity_on_hand < self.quantity:
                    raise ValidationError(f"Cannot adjust down by {self.quantity}. Only {stock.quantity_on_hand} available at {self.source_branch.name}.")
                stock.quantity_on_hand = stock.quantity_on_hand - self.quantity
                stock.save(update_fields=['quantity_on_hand'])


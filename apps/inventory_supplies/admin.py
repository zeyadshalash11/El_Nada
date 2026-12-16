from django.contrib import admin
from apps.drilling_rentals.admin import BaseAuditAdmin
from .models import ItemCategory, InventoryItem, WarehouseStock, StockMovement


class WarehouseStockInline(admin.TabularInline):
    model = WarehouseStock
    extra = 0
    fields = ('branch', 'quantity_on_hand', 'bin_location', 'last_restock_date')
    show_change_link = True


@admin.register(ItemCategory)
class ItemCategoryAdmin(BaseAuditAdmin):
    list_display = ('name', 'code', 'is_active', 'items_count', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'code', 'description')
    ordering = ('name',)

    @admin.display(description="Catalogued Items")
    def items_count(self, obj):
        return obj.items.count()


@admin.register(InventoryItem)
class InventoryItemAdmin(BaseAuditAdmin):
    list_display = (
        'item_code',
        'name',
        'category',
        'part_number',
        'manufacturer',
        'unit_of_measure',
        'unit_cost',
        'currency',
        'total_stock_display',
        'minimum_reorder_level',
        'is_low_stock_badge',
        'is_active',
    )
    list_filter = ('category', 'unit_of_measure', 'currency', 'is_active')
    search_fields = ('item_code', 'name', 'part_number', 'manufacturer', 'description')
    ordering = ('category', 'item_code')
    inlines = [WarehouseStockInline]

    fieldsets = (
        ('Item Identification', {
            'fields': ('item_code', 'name', 'category', 'is_active')
        }),
        ('Catalog & Technical Specs', {
            'fields': ('part_number', 'manufacturer', 'unit_of_measure', 'description')
        }),
        ('Valuation & Thresholds', {
            'fields': ('unit_cost', 'currency', 'minimum_reorder_level')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )

    @admin.display(description="Total Stock")
    def total_stock_display(self, obj):
        return f"{obj.total_stock} {obj.get_unit_of_measure_display()}"

    @admin.display(boolean=True, description="Low Stock Alert")
    def is_low_stock_badge(self, obj):
        return obj.is_low_stock


@admin.register(WarehouseStock)
class WarehouseStockAdmin(BaseAuditAdmin):
    list_display = (
        'inventory_item',
        'branch',
        'quantity_on_hand',
        'bin_location',
        'last_restock_date',
        'is_low_stock_badge',
    )
    list_filter = ('branch', 'last_restock_date')
    search_fields = (
        'inventory_item__item_code',
        'inventory_item__name',
        'branch__code',
        'branch__name',
        'bin_location',
    )
    raw_id_fields = ('inventory_item',)

    @admin.display(boolean=True, description="Low Stock Alert")
    def is_low_stock_badge(self, obj):
        return obj.is_low_stock


@admin.register(StockMovement)
class StockMovementAdmin(BaseAuditAdmin):
    list_display = (
        'movement_type',
        'inventory_item',
        'quantity_display',
        'source_branch',
        'destination_branch',
        'reference_number',
        'movement_date',
        'created_by',
    )
    list_filter = ('movement_type', 'source_branch', 'destination_branch', 'movement_date')
    search_fields = (
        'reference_number',
        'inventory_item__item_code',
        'inventory_item__name',
        'notes',
    )
    date_hierarchy = 'movement_date'
    raw_id_fields = ('inventory_item',)

    @admin.display(description="Quantity")
    def quantity_display(self, obj):
        return f"{obj.quantity} {obj.inventory_item.unit_of_measure}"

    def get_readonly_fields(self, request, obj=None):
        ro = list(super().get_readonly_fields(request, obj))
        if obj:  # Posted movements cannot have core transactional fields modified
            ro += ['movement_type', 'inventory_item', 'source_branch', 'destination_branch', 'quantity']
        return ro

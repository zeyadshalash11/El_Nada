from django.contrib import admin
from .models import FreeZoneShipment, DispatchManifest, Driver, Vehicle


class BaseAuditAdmin(admin.ModelAdmin):
    """Base ModelAdmin ensuring created_by and updated_by are populated automatically."""
    readonly_fields = ('created_by', 'updated_by', 'created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


class DispatchManifestInline(admin.TabularInline):
    model = DispatchManifest
    extra = 0
    fields = ('manifest_number', 'carrier_name', 'destination_region', 'destination_field', 'transit_permit_number', 'status', 'departure_time')
    show_change_link = True


@admin.register(FreeZoneShipment)
class FreeZoneShipmentAdmin(BaseAuditAdmin):
    list_display = (
        'bill_of_lading',
        'customs_declaration_number',
        'port_of_entry',
        'container_number',
        'shipper',
        'declared_value_display',
        'arrival_date',
        'clearance_date',
        'status',
    )
    list_filter = ('port_of_entry', 'status', 'arrival_date')
    search_fields = (
        'bill_of_lading',
        'customs_declaration_number',
        'container_number',
        'shipper',
        'consignee',
        'goods_description',
        'notes',
    )
    date_hierarchy = 'arrival_date'
    inlines = [DispatchManifestInline]

    fieldsets = (
        ('Customs & Port Registration', {
            'fields': ('bill_of_lading', 'customs_declaration_number', 'port_of_entry', 'status', 'customs_law_reference')
        }),
        ('Cargo & Commercial Details', {
            'fields': ('container_number', 'shipper', 'consignee', 'declared_value_usd', 'goods_description')
        }),
        ('Clearance Timeline', {
            'fields': ('arrival_date', 'clearance_date', 'notes')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )

    @admin.display(description="Declared Value (USD)")
    def declared_value_display(self, obj):
        return f"${obj.declared_value_usd:,.2f}"


@admin.register(DispatchManifest)
class DispatchManifestAdmin(BaseAuditAdmin):
    list_display = (
        'manifest_number',
        'carrier_name',
        'destination_region',
        'destination_field',
        'driver_name',
        'vehicle_plate',
        'transit_permit_number',
        'status',
        'departure_time',
    )
    list_filter = ('destination_region', 'status', 'carrier_name', 'departure_time')
    search_fields = (
        'manifest_number',
        'carrier_name',
        'destination_field',
        'transit_permit_number',
        'driver_name',
        'vehicle_plate',
        'cargo_summary',
        'notes',
    )
    date_hierarchy = 'departure_time'
    raw_id_fields = ('shipment',)

    fieldsets = (
        ('Manifest & Route', {
            'fields': ('manifest_number', 'carrier_name', 'destination_region', 'destination_field', 'status')
        }),
        ('Security & Transit Permits', {
            'fields': ('transit_permit_number', 'driver_name', 'driver_phone', 'driver_license', 'vehicle_plate')
        }),
        ('Cargo & Associated Shipment', {
            'fields': ('shipment', 'cargo_summary', 'notes')
        }),
        ('Timeline', {
            'fields': ('departure_time', 'estimated_arrival_time', 'actual_arrival_time')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )


@admin.register(Driver)
class DriverAdmin(BaseAuditAdmin):
    list_display = ('name', 'phone', 'carrier_company', 'license_number', 'national_id', 'is_active')
    list_filter = ('carrier_company', 'is_active')
    search_fields = ('name', 'phone', 'license_number', 'national_id', 'carrier_company', 'notes')
    list_editable = ('is_active',)


@admin.register(Vehicle)
class VehicleAdmin(BaseAuditAdmin):
    list_display = ('plate_number', 'vehicle_type', 'carrier_company', 'capacity', 'assigned_driver', 'is_active')
    list_filter = ('vehicle_type', 'carrier_company', 'is_active')
    search_fields = ('plate_number', 'carrier_company', 'capacity', 'notes')
    list_editable = ('is_active',)
    raw_id_fields = ('assigned_driver',)


from django.contrib import admin
from django.utils.html import format_html
from .models import Project, Building, Unit, UnitBooking, Installment


class BuildingInline(admin.TabularInline):
    model = Building
    extra = 1
    fields = ('building_number', 'name', 'total_floors')
    show_change_link = True


class UnitInline(admin.TabularInline):
    model = Unit
    extra = 1
    fields = ('unit_code', 'floor', 'unit_type', 'area', 'base_price', 'status')
    show_change_link = True


class InstallmentInline(admin.TabularInline):
    model = Installment
    extra = 1
    fields = ('installment_type', 'due_date', 'amount', 'paid_amount', 'status', 'payment_date')
    show_change_link = True


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'branch', 'location', 'start_date', 'expected_completion_date', 'is_active', 'created_at')
    list_filter = ('branch', 'is_active', 'start_date')
    search_fields = ('code', 'name', 'location', 'description')
    date_hierarchy = 'created_at'
    inlines = [BuildingInline]
    ordering = ('code',)

    fieldsets = (
        ('Project Identification', {
            'fields': ('branch', 'code', 'name', 'is_active')
        }),
        ('Location & Timeline', {
            'fields': ('location', 'start_date', 'expected_completion_date', 'description')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )
    readonly_fields = ('created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ('building_number', 'name', 'project', 'total_floors', 'units_count', 'created_at')
    list_filter = ('project__branch', 'project')
    search_fields = ('building_number', 'name', 'project__name', 'project__code')
    date_hierarchy = 'created_at'
    inlines = [UnitInline]
    ordering = ('project', 'building_number')

    def units_count(self, obj):
        return obj.units.count()
    units_count.short_description = "Total Units"


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ('unit_code', 'building', 'project_name', 'floor', 'unit_type', 'area', 'base_price_display', 'status')
    list_filter = ('status', 'unit_type', 'building__project', 'building')
    search_fields = ('unit_code', 'building__building_number', 'building__project__name', 'building__project__code')
    list_editable = ('status',)
    ordering = ('building', 'floor', 'unit_code')

    def project_name(self, obj):
        return obj.building.project.name
    project_name.short_description = "Project"

    def base_price_display(self, obj):
        return f"{obj.base_price:,.2f} EGP"
    base_price_display.short_description = "Base Price"
    base_price_display.admin_order_field = 'base_price'


@admin.register(UnitBooking)
class UnitBookingAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'client_name', 'unit_code_display', 'national_id', 'phone',
        'booking_date', 'total_contract_value_display', 'paid_summary'
    )
    list_filter = ('booking_date', 'unit__building__project')
    search_fields = ('client_name', 'national_id', 'phone', 'unit__unit_code', 'notes')
    date_hierarchy = 'booking_date'
    inlines = [InstallmentInline]
    ordering = ('-booking_date',)

    def unit_code_display(self, obj):
        return f"{obj.unit.building.project.code} / {obj.unit.unit_code}"
    unit_code_display.short_description = "Unit"

    def total_contract_value_display(self, obj):
        return f"{obj.total_contract_value:,.2f} EGP"
    total_contract_value_display.short_description = "Contract Value"
    total_contract_value_display.admin_order_field = 'total_contract_value'

    def paid_summary(self, obj):
        paid = obj.total_paid_amount
        total = obj.total_contract_value
        pct = (paid / total * 100) if total else 0
        return f"{paid:,.2f} EGP ({pct:.0f}%)"
    paid_summary.short_description = "Paid Status"


@admin.register(Installment)
class InstallmentAdmin(admin.ModelAdmin):
    list_display = (
        'id', 'booking_ref', 'installment_type', 'due_date',
        'amount_display', 'status', 'payment_date'
    )
    list_filter = ('status', 'installment_type', 'due_date')
    search_fields = ('booking__client_name', 'booking__unit__unit_code', 'notes')
    date_hierarchy = 'due_date'
    list_editable = ('status',)
    ordering = ('due_date',)

    def booking_ref(self, obj):
        return f"{obj.booking.client_name} ({obj.booking.unit.unit_code})"
    booking_ref.short_description = "Booking / Client"

    def amount_display(self, obj):
        return f"{obj.amount:,.2f} EGP"
    amount_display.short_description = "Amount"
    amount_display.admin_order_field = 'amount'

    def status_badge(self, obj):
        colors = {
            'PENDING': ('#3B82F6', '#EFF6FF'),  # Blue
            'PAID': ('#10B981', '#ECFDF5'),     # Emerald
            'OVERDUE': ('#EF4444', '#FEF2F2'),  # Red
        }
        fg, bg = colors.get(obj.status, ('#6B7280', '#F3F4F6'))
        return format_html(
            '<span style="background-color: {}; color: {}; padding: 3px 8px; border-radius: 9999px; font-weight: 600; font-size: 0.75rem;">{}</span>',
            bg, fg, obj.get_status_display()
        )
    status_badge.short_description = "Status"
    status_badge.admin_order_field = 'status'

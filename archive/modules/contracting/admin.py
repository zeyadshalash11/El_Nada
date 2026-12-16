from django.contrib import admin
from django.utils.html import format_html
from .models import Contractor, WorkItem, ContractorExtract


@admin.register(Contractor)
class ContractorAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'commercial_registration', 'phone', 'contact_person', 'balance_display', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('company_name', 'commercial_registration', 'contact_person', 'phone', 'tax_id')
    date_hierarchy = 'created_at'
    ordering = ('company_name',)
    list_editable = ('is_active',)

    fieldsets = (
        ('Company Profile', {
            'fields': ('company_name', 'commercial_registration', 'tax_id', 'is_active')
        }),
        ('Contact Info', {
            'fields': ('contact_person', 'phone', 'address')
        }),
        ('Financial Position', {
            'fields': ('balance',)
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )
    readonly_fields = ('created_at', 'updated_at')

    def balance_display(self, obj):
        return f"{obj.balance:,.2f} EGP"
    balance_display.short_description = "Balance"
    balance_display.admin_order_field = 'balance'

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(WorkItem)
class WorkItemAdmin(admin.ModelAdmin):
    list_display = ('item_code', 'description_short', 'measurement_unit', 'default_unit_rate_display', 'is_active')
    list_filter = ('measurement_unit', 'is_active')
    search_fields = ('item_code', 'description')
    ordering = ('item_code',)

    def description_short(self, obj):
        return obj.description[:60] + ('...' if len(obj.description) > 60 else '')
    description_short.short_description = "Description"

    def default_unit_rate_display(self, obj):
        return f"{obj.default_unit_rate:,.2f} EGP"
    default_unit_rate_display.short_description = "Unit Rate"
    default_unit_rate_display.admin_order_field = 'default_unit_rate'


@admin.register(ContractorExtract)
class ContractorExtractAdmin(admin.ModelAdmin):
    list_display = (
        'extract_number', 'contractor', 'project', 'date',
        'gross_amount_display', 'retention_display', 'net_payable_display', 'status_badge'
    )
    list_filter = ('status', 'project', 'contractor', 'date')
    search_fields = ('extract_number', 'contractor__company_name', 'project__name', 'notes')
    date_hierarchy = 'date'
    ordering = ('-date', '-id')
    readonly_fields = ('retention_amount', 'net_payable_amount', 'created_at', 'updated_at')

    fieldsets = (
        ('Extract Details', {
            'fields': ('extract_number', 'contractor', 'project', 'date', 'status')
        }),
        ('Valuation & Computations', {
            'fields': (
                'gross_amount', 'retention_percentage', 'retention_amount',
                'advance_payment_deduction', 'net_payable_amount'
            )
        }),
        ('Remarks', {
            'fields': ('notes',)
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )

    actions = ['mark_as_approved', 'mark_as_paid']

    def gross_amount_display(self, obj):
        return f"{obj.gross_amount:,.2f} EGP"
    gross_amount_display.short_description = "Gross Amount"
    gross_amount_display.admin_order_field = 'gross_amount'

    def retention_display(self, obj):
        return f"{obj.retention_amount:,.2f} EGP ({obj.retention_percentage}%)"
    retention_display.short_description = "Retention"

    def net_payable_display(self, obj):
        return f"{obj.net_payable_amount:,.2f} EGP"
    net_payable_display.short_description = "Net Payable"
    net_payable_display.admin_order_field = 'net_payable_amount'

    def status_badge(self, obj):
        colors = {
            'DRAFT': ('#6B7280', '#F3F4F6'),      # Gray
            'APPROVED': ('#3B82F6', '#EFF6FF'),   # Blue
            'PAID': ('#10B981', '#ECFDF5'),       # Emerald
        }
        fg, bg = colors.get(obj.status, ('#6B7280', '#F3F4F6'))
        return format_html(
            '<span style="background-color: {}; color: {}; padding: 3px 10px; border-radius: 9999px; font-weight: 600; font-size: 0.75rem;">{}</span>',
            bg, fg, obj.get_status_display()
        )
    status_badge.short_description = "Status"
    status_badge.admin_order_field = 'status'

    @admin.action(description="Mark selected extracts as Approved")
    def mark_as_approved(self, request, queryset):
        queryset.update(status='APPROVED')

    @admin.action(description="Mark selected extracts as Paid")
    def mark_as_paid(self, request, queryset):
        queryset.update(status='PAID')

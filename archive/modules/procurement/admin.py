from django.contrib import admin
from django.utils.html import format_html
from .models import Supplier, PurchaseInvoice


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'contact_person', 'phone', 'email', 'balance_display', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('code', 'name', 'contact_person', 'phone', 'tax_number')
    date_hierarchy = 'created_at'
    ordering = ('name',)
    list_editable = ('is_active',)

    fieldsets = (
        ('Supplier Information', {
            'fields': ('code', 'name', 'is_active')
        }),
        ('Contact & Tax', {
            'fields': ('contact_person', 'phone', 'email', 'tax_number', 'address')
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


@admin.register(PurchaseInvoice)
class PurchaseInvoiceAdmin(admin.ModelAdmin):
    list_display = (
        'invoice_number', 'supplier', 'project', 'date', 'due_date',
        'total_amount_display', 'paid_amount_display', 'payment_status_badge'
    )
    list_filter = ('payment_status', 'supplier', 'project', 'date')
    search_fields = ('invoice_number', 'supplier__name', 'notes')
    date_hierarchy = 'date'
    ordering = ('-date', '-id')

    fieldsets = (
        ('Invoice Identification', {
            'fields': ('invoice_number', 'supplier', 'project', 'date', 'due_date')
        }),
        ('Amounts & Settlement', {
            'fields': ('total_amount', 'paid_amount', 'payment_status')
        }),
        ('Itemization & Notes', {
            'fields': ('notes',)
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )
    readonly_fields = ('created_at', 'updated_at')

    actions = ['mark_as_paid', 'mark_as_unpaid']

    def total_amount_display(self, obj):
        return f"{obj.total_amount:,.2f} EGP"
    total_amount_display.short_description = "Total Amount"
    total_amount_display.admin_order_field = 'total_amount'

    def paid_amount_display(self, obj):
        return f"{obj.paid_amount:,.2f} EGP"
    paid_amount_display.short_description = "Paid Amount"
    paid_amount_display.admin_order_field = 'paid_amount'

    def payment_status_badge(self, obj):
        colors = {
            'UNPAID': ('#EF4444', '#FEF2F2'),          # Red
            'PARTIALLY_PAID': ('#F59E0B', '#FFFBEB'), # Amber
            'PAID': ('#10B981', '#ECFDF5'),           # Emerald
        }
        fg, bg = colors.get(obj.payment_status, ('#6B7280', '#F3F4F6'))
        return format_html(
            '<span style="background-color: {}; color: {}; padding: 3px 10px; border-radius: 9999px; font-weight: 600; font-size: 0.75rem;">{}</span>',
            bg, fg, obj.get_payment_status_display()
        )
    payment_status_badge.short_description = "Payment Status"
    payment_status_badge.admin_order_field = 'payment_status'

    @admin.action(description="Mark selected invoices as Paid")
    def mark_as_paid(self, request, queryset):
        for inv in queryset:
            inv.paid_amount = inv.total_amount
            inv.payment_status = 'PAID'
            inv.save()

    @admin.action(description="Mark selected invoices as Unpaid")
    def mark_as_unpaid(self, request, queryset):
        queryset.update(payment_status='UNPAID', paid_amount=0)

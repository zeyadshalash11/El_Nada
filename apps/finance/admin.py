"""
Django admin registrations, inlines, and status badges for the Financial Management domain.
"""

from django.contrib import admin
from django.utils.html import format_html

from apps.core.admin import BaseAuditAdmin
from .models import (
    BackToBackDeal,
    Client,
    ClientInvoice,
    ContractSchedule,
    ContractScheduleItem,
    CustodyExpenseLine,
    CustodyLiquidation,
    InvoiceLineItem,
    PassThroughSupply,
    Project,
    Site,
    SiteCustodyFloat,
    Supplier,
    SupplierBill,
    SupplierBillLineItem,
    TimesheetEntry,
    TripTicket,
)


# ==============================================================================
# Inlines
# ==============================================================================

class InvoiceLineItemInline(admin.TabularInline):
    model = InvoiceLineItem
    extra = 1
    fields = ('line_type', 'description', 'quantity', 'unit_of_measure', 'unit_price', 'total_price', 'operational_reference')


class SupplierBillLineItemInline(admin.TabularInline):
    model = SupplierBillLineItem
    extra = 1
    fields = ('expense_category', 'description', 'quantity', 'unit_cost', 'total_cost')


class CustodyExpenseLineInline(admin.TabularInline):
    model = CustodyExpenseLine
    extra = 1
    fields = ('expense_date', 'expense_type', 'expense_category', 'description', 'receipt_number', 'vendor_name', 'amount', 'receipt_attachment')


class ContractScheduleItemInline(admin.TabularInline):
    model = ContractScheduleItem
    extra = 1
    fields = ('item_code', 'description', 'service_category', 'agreed_unit_rate', 'max_authorized_quantity', 'consumed_quantity', 'unit_of_measure', 'is_active')


# ==============================================================================
# Commercial Master Admins
# ==============================================================================

@admin.register(Client)
class ClientAdmin(BaseAuditAdmin):
    list_display = ('code', 'name', 'contact_person', 'phone', 'default_currency', 'payment_terms_days', 'is_active')
    list_filter = ('default_currency', 'is_active')
    search_fields = ('code', 'name', 'contact_person', 'email', 'phone', 'tax_id')
    ordering = ('code',)


@admin.register(Project)
class ProjectAdmin(BaseAuditAdmin):
    list_display = ('code', 'name', 'client', 'branch', 'start_date', 'end_date', 'budget_usd', 'status')
    list_filter = ('status', 'branch', 'client')
    search_fields = ('code', 'name', 'client__name', 'client__code')
    ordering = ('-start_date', 'code')


@admin.register(Site)
class SiteAdmin(BaseAuditAdmin):
    list_display = ('code', 'name', 'project', 'client', 'region', 'is_offshore')
    list_filter = ('region', 'is_offshore')
    search_fields = ('code', 'name', 'coordinates')
    ordering = ('region', 'name')


@admin.register(Supplier)
class SupplierAdmin(BaseAuditAdmin):
    list_display = ('code', 'name', 'supplier_type', 'contact_person', 'phone', 'payment_terms_days', 'is_active')
    list_filter = ('supplier_type', 'is_active')
    search_fields = ('code', 'name', 'contact_person', 'email', 'phone', 'tax_id')
    ordering = ('code',)


# ==============================================================================
# Invoicing & Operations Admins
# ==============================================================================

@admin.register(ClientInvoice)
class ClientInvoiceAdmin(BaseAuditAdmin):
    list_display = ('invoice_number', 'client', 'project', 'issue_date', 'due_date', 'currency', 'subtotal', 'tax_amount', 'total_amount', 'status_badge')
    list_filter = ('status', 'currency', 'issue_date', 'client')
    search_fields = ('invoice_number', 'client__name', 'client__code', 'notes')
    date_hierarchy = 'issue_date'
    inlines = [InvoiceLineItemInline]

    @admin.display(description="Status")
    def status_badge(self, obj):
        colors = {
            'DRAFT': '#6B7280',
            'SUBMITTED': '#2563EB',
            'APPROVED': '#059669',
            'PARTIALLY_PAID': '#D97706',
            'PAID': '#10B981',
            'CANCELLED': '#EF4444',
        }
        color = colors.get(obj.status, '#6B7280')
        return format_html(
            '<span style="background-color: {}; color: white; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 11px;">{}</span>',
            color,
            obj.get_status_display()
        )


@admin.register(TimesheetEntry)
class TimesheetEntryAdmin(BaseAuditAdmin):
    list_display = ('entry_number', 'employee_name', 'role_title', 'date', 'hours_regular', 'hours_overtime', 'day_rate', 'hourly_rate', 'billable_amount_display', 'is_billed')
    list_filter = ('is_billed', 'date', 'client', 'role_title')
    search_fields = ('entry_number', 'employee_name', 'role_title')
    date_hierarchy = 'date'

    @admin.display(description="Billable Amount")
    def billable_amount_display(self, obj):
        return f"{obj.calculate_billable_amount()}"


@admin.register(TripTicket)
class TripTicketAdmin(BaseAuditAdmin):
    list_display = ('ticket_number', 'client', 'origin', 'destination', 'cargo_type', 'distance_km', 'rate_per_km', 'trip_cost_display', 'is_billed')
    list_filter = ('cargo_type', 'is_billed', 'departure_date', 'client')
    search_fields = ('ticket_number', 'origin', 'destination', 'truck_plate', 'driver_name')
    date_hierarchy = 'departure_date'

    @admin.display(description="Trip Cost")
    def trip_cost_display(self, obj):
        return f"{obj.calculate_trip_cost()}"


# ==============================================================================
# Supplier AP Admin
# ==============================================================================

@admin.register(SupplierBill)
class SupplierBillAdmin(BaseAuditAdmin):
    list_display = ('bill_number', 'supplier', 'reference_po', 'bill_date', 'due_date', 'currency', 'total_amount', 'status_badge')
    list_filter = ('status', 'currency', 'bill_date', 'supplier')
    search_fields = ('bill_number', 'supplier__name', 'reference_po')
    date_hierarchy = 'bill_date'
    inlines = [SupplierBillLineItemInline]

    @admin.display(description="Status")
    def status_badge(self, obj):
        colors = {
            'DRAFT': '#6B7280',
            'APPROVED': '#2563EB',
            'PAID': '#10B981',
            'CANCELLED': '#EF4444',
        }
        color = colors.get(obj.status, '#6B7280')
        return format_html(
            '<span style="background-color: {}; color: white; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 11px;">{}</span>',
            color,
            obj.get_status_display()
        )


# ==============================================================================
# Back-to-Back Deals Admin
# ==============================================================================

@admin.register(BackToBackDeal)
class BackToBackDealAdmin(BaseAuditAdmin):
    list_display = ('deal_number', 'title', 'client', 'supplier', 'deal_type', 'client_revenue', 'supplier_cost', 'gross_profit_display', 'profit_margin_badge', 'status')
    list_filter = ('deal_type', 'status', 'currency')
    search_fields = ('deal_number', 'title', 'client__name', 'supplier__name')

    @admin.display(description="Gross Profit")
    def gross_profit_display(self, obj):
        val = obj.calculate_gross_profit()
        color = '#059669' if val >= 0 else '#DC2626'
        return format_html('<span style="color: {}; font-weight: bold;">{} {}</span>', color, val, obj.currency)

    @admin.display(description="Margin %")
    def profit_margin_badge(self, obj):
        margin = obj.calculate_profit_margin()
        bg = '#10B981' if margin >= 15 else ('#F59E0B' if margin > 0 else '#EF4444')
        return format_html(
            '<span style="background-color: {}; color: white; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 11px;">{}%</span>',
            bg,
            margin
        )


# ==============================================================================
# Site Custody Liquidation Admin
# ==============================================================================

@admin.register(SiteCustodyFloat)
class SiteCustodyFloatAdmin(BaseAuditAdmin):
    list_display = ('float_number', 'custodian', 'project', 'site', 'advance_amount', 'advance_date', 'currency', 'liquidated_display', 'remaining_display', 'status')
    list_filter = ('status', 'currency', 'advance_date')
    search_fields = ('float_number', 'custodian__username', 'custodian__first_name', 'custodian__last_name')
    date_hierarchy = 'advance_date'

    @admin.display(description="Total Liquidated")
    def liquidated_display(self, obj):
        return f"{obj.total_liquidated()} {obj.currency}"

    @admin.display(description="Remaining Balance")
    def remaining_display(self, obj):
        bal = obj.remaining_balance()
        color = '#059669' if bal >= 0 else '#DC2626'
        return format_html('<span style="color: {}; font-weight: bold;">{} {}</span>', color, bal, obj.currency)


@admin.register(CustodyLiquidation)
class CustodyLiquidationAdmin(BaseAuditAdmin):
    list_display = ('liquidation_number', 'custody_float', 'liquidation_date', 'opex_display', 'gna_display', 'total_expenses_display', 'settlement_balance_display', 'status')
    list_filter = ('status', 'liquidation_date')
    search_fields = ('liquidation_number', 'custody_float__float_number')
    date_hierarchy = 'liquidation_date'
    inlines = [CustodyExpenseLineInline]

    @admin.display(description="OpEx")
    def opex_display(self, obj):
        return f"{obj.calculate_total_opex()}"

    @admin.display(description="G&A")
    def gna_display(self, obj):
        return f"{obj.calculate_total_g_and_a()}"

    @admin.display(description="Total Expenses")
    def total_expenses_display(self, obj):
        return f"{obj.calculate_total_expenses()}"

    @admin.display(description="Settlement Balance")
    def settlement_balance_display(self, obj):
        bal = obj.calculate_settlement_balance()
        if bal > 0:
            return format_html('<span style="color: #059669; font-weight: bold;">+{} (Surplus)</span>', bal)
        elif bal < 0:
            return format_html('<span style="color: #DC2626; font-weight: bold;">{} (Deficit)</span>', bal)
        return format_html('<span style="color: #6B7280; font-weight: bold;">0.00 (Balanced)</span>')


# ==============================================================================
# Pass-Through Supply Admin
# ==============================================================================

@admin.register(PassThroughSupply)
class PassThroughSupplyAdmin(BaseAuditAdmin):
    list_display = ('transaction_number', 'supplier', 'client', 'item_description', 'quantity', 'supplier_total_cost', 'client_total_price', 'gross_profit_display', 'profit_margin_badge', 'status')
    list_filter = ('status', 'delivery_date', 'supplier', 'client')
    search_fields = ('transaction_number', 'item_description', 'supplier_po_reference', 'client_delivery_ticket')
    date_hierarchy = 'delivery_date'

    @admin.display(description="Gross Profit")
    def gross_profit_display(self, obj):
        val = obj.calculate_gross_profit()
        color = '#059669' if val >= 0 else '#DC2626'
        return format_html('<span style="color: {}; font-weight: bold;">{}</span>', color, val)

    @admin.display(description="Margin %")
    def profit_margin_badge(self, obj):
        margin = obj.calculate_profit_margin()
        bg = '#10B981' if margin >= 15 else ('#F59E0B' if margin > 0 else '#EF4444')
        return format_html(
            '<span style="background-color: {}; color: white; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 11px;">{}%</span>',
            bg,
            margin
        )


# ==============================================================================
# Contract Line-Item Scope Admin
# ==============================================================================

@admin.register(ContractSchedule)
class ContractScheduleAdmin(BaseAuditAdmin):
    list_display = ('schedule_number', 'contract_reference', 'client', 'title', 'start_date', 'end_date', 'ceiling_budget_usd', 'is_active')
    list_filter = ('is_active', 'start_date', 'client')
    search_fields = ('schedule_number', 'contract_reference', 'title', 'client__name')
    inlines = [ContractScheduleItemInline]

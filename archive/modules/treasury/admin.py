from django.contrib import admin
from django.utils.html import format_html
from .models import CashAccount, BankAccount, PaymentVoucher, Cheque


@admin.register(CashAccount)
class CashAccountAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'branch', 'current_balance_display', 'custodian', 'is_active', 'created_at')
    list_filter = ('branch', 'is_active')
    search_fields = ('code', 'name', 'custodian')
    date_hierarchy = 'created_at'
    ordering = ('code',)
    list_editable = ('is_active',)

    def current_balance_display(self, obj):
        return f"{obj.current_balance:,.2f} EGP"
    current_balance_display.short_description = "Current Balance"
    current_balance_display.admin_order_field = 'current_balance'


@admin.register(BankAccount)
class BankAccountAdmin(admin.ModelAdmin):
    list_display = ('bank_name', 'account_number', 'account_name', 'iban', 'current_balance_display', 'is_active')
    list_filter = ('currency', 'is_active', 'branch')
    search_fields = ('bank_name', 'account_number', 'account_name', 'iban', 'swift_code')
    ordering = ('bank_name', 'account_number')
    list_editable = ('is_active',)

    def current_balance_display(self, obj):
        return f"{obj.current_balance:,.2f} {obj.currency}"
    current_balance_display.short_description = "Current Balance"
    current_balance_display.admin_order_field = 'current_balance'


@admin.register(PaymentVoucher)
class PaymentVoucherAdmin(admin.ModelAdmin):
    list_display = (
        'voucher_number', 'voucher_type_badge', 'source',
        'account_display', 'amount_display', 'date', 'related_party_reference', 'is_posted'
    )
    list_filter = ('voucher_type', 'source', 'is_posted', 'date')
    search_fields = ('voucher_number', 'related_party_reference', 'description')
    date_hierarchy = 'date'
    ordering = ('-date', '-id')

    fieldsets = (
        ('Voucher Classification', {
            'fields': ('voucher_number', 'voucher_type', 'source', 'date', 'is_posted')
        }),
        ('Financial Allocation', {
            'fields': ('amount', 'cash_account', 'bank_account')
        }),
        ('Parties & Details', {
            'fields': ('related_party_reference', 'description')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )
    readonly_fields = ('created_at', 'updated_at')

    def voucher_type_badge(self, obj):
        if obj.voucher_type == 'RECEIPT':
            return format_html(
                '<span style="background-color: #ECFDF5; color: #059669; padding: 3px 8px; border-radius: 9999px; font-weight: 600; font-size: 0.75rem;">+ RECEIPT</span>'
            )
        return format_html(
            '<span style="background-color: #FEF2F2; color: #DC2626; padding: 3px 8px; border-radius: 9999px; font-weight: 600; font-size: 0.75rem;">- PAYMENT</span>'
        )
    voucher_type_badge.short_description = "Type"
    voucher_type_badge.admin_order_field = 'voucher_type'

    def account_display(self, obj):
        if obj.source == 'CASH' and obj.cash_account:
            return f"Safe: {obj.cash_account.name}"
        if obj.source == 'BANK' and obj.bank_account:
            return f"Bank: {obj.bank_account.bank_name}"
        return "-"
    account_display.short_description = "Account / Safe"

    def amount_display(self, obj):
        return f"{obj.amount:,.2f} EGP"
    amount_display.short_description = "Amount"
    amount_display.admin_order_field = 'amount'


@admin.register(Cheque)
class ChequeAdmin(admin.ModelAdmin):
    list_display = (
        'cheque_number', 'cheque_type', 'bank_name', 'due_date',
        'amount_display', 'status', 'drawer_name'
    )
    list_filter = ('cheque_type', 'status', 'due_date', 'bank_name')
    search_fields = ('cheque_number', 'bank_name', 'drawer_name', 'notes')
    date_hierarchy = 'due_date'
    ordering = ('due_date',)
    list_editable = ('status',)

    fieldsets = (
        ('Cheque Information', {
            'fields': ('cheque_number', 'cheque_type', 'status', 'bank_name', 'drawer_name')
        }),
        ('Amounts & Schedule', {
            'fields': ('amount', 'due_date', 'issue_date', 'bank_account')
        }),
        ('Remarks', {
            'fields': ('notes',)
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )
    readonly_fields = ('created_at', 'updated_at')

    def amount_display(self, obj):
        return f"{obj.amount:,.2f} EGP"
    amount_display.short_description = "Amount"
    amount_display.admin_order_field = 'amount'

    def status_badge(self, obj):
        colors = {
            'IN_PORTFOLIO': ('#6B7280', '#F3F4F6'),     # Gray
            'UNDER_COLLECTION': ('#F59E0B', '#FFFBEB'), # Amber
            'COLLECTED': ('#10B981', '#ECFDF5'),        # Emerald
            'BOUNCED': ('#EF4444', '#FEF2F2'),          # Red
        }
        fg, bg = colors.get(obj.status, ('#6B7280', '#F3F4F6'))
        return format_html(
            '<span style="background-color: {}; color: {}; padding: 3px 8px; border-radius: 9999px; font-weight: 600; font-size: 0.75rem;">{}</span>',
            bg, fg, obj.get_status_display()
        )
    status_badge.short_description = "Status"
    status_badge.admin_order_field = 'status'

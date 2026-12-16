from django import forms
from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from .models import DrillingTool, RentalContract, ToolInspectionCert, MobilizationTicket


class BaseAuditAdmin(admin.ModelAdmin):
    """Base ModelAdmin ensuring created_by and updated_by are populated automatically."""
    readonly_fields = ('created_by', 'updated_by', 'created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


class ToolInspectionCertInline(admin.TabularInline):
    model = ToolInspectionCert
    extra = 0
    fields = ('certificate_number', 'inspection_agency', 'inspection_type', 'test_date', 'expiry_date', 'result')
    show_change_link = True


@admin.register(DrillingTool)
class DrillingToolAdmin(BaseAuditAdmin):
    list_display = (
        'serial_number',
        'tool_type',
        'api_connection',
        'grade',
        'outer_diameter',
        'cumulative_drilling_hours',
        'status',
        'inspection_expiry_date',
        'is_certified_badge',
    )
    list_filter = ('tool_type', 'status', 'grade', 'inspection_expiry_date')
    search_fields = ('serial_number', 'api_connection', 'grade', 'description', 'notes')
    ordering = ('serial_number',)
    list_editable = ('status',)
    inlines = [ToolInspectionCertInline]

    fieldsets = (
        ('Tool Identification', {
            'fields': ('serial_number', 'tool_type', 'description', 'status', 'current_location')
        }),
        ('Technical Specifications', {
            'fields': ('api_connection', 'grade', 'outer_diameter', 'inner_diameter', 'length_feet', 'cumulative_drilling_hours')
        }),
        ('Certification & Inspection', {
            'fields': ('inspection_expiry_date', 'notes')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )

    @admin.display(boolean=True, description="Inspection Valid")
    def is_certified_badge(self, obj):
        return obj.is_inspection_valid


class MobilizationTicketInline(admin.TabularInline):
    model = MobilizationTicket
    extra = 0
    fields = ('ticket_number', 'origin', 'destination', 'driver_name', 'truck_plate', 'receiving_engineer', 'status', 'dispatch_date')
    show_change_link = True


class RentalContractAdminForm(forms.ModelForm):
    class Meta:
        model = RentalContract
        fields = '__all__'

    def clean_tools(self):
        tools = self.cleaned_data.get('tools')
        status = self.cleaned_data.get('status')
        if status == RentalContract.ContractStatus.ACTIVE and tools:
            for tool in tools:
                conflicts = tool.rental_contracts.filter(status=RentalContract.ContractStatus.ACTIVE)
                if self.instance.pk:
                    conflicts = conflicts.exclude(pk=self.instance.pk)
                if conflicts.exists():
                    other = conflicts.first()
                    raise forms.ValidationError(
                        f"Tool {tool.serial_number} is already allocated to active contract {other.contract_number} on rig {other.rig_name}."
                    )
                if not tool.is_inspection_valid:
                    raise forms.ValidationError(
                        f"Tool {tool.serial_number} cannot be allocated to an active contract: NDT inspection expired or missing."
                    )
        return tools


@admin.register(RentalContract)
class RentalContractAdmin(BaseAuditAdmin):
    form = RentalContractAdminForm
    list_display = (
        'contract_number',
        'client_name',
        'rig_name',
        'day_rate_usd',
        'start_date',
        'end_date',
        'rental_days_display',
        'total_cost_display',
        'status',
    )
    list_filter = ('status', 'client_name', 'start_date')
    search_fields = ('contract_number', 'client_name', 'rig_name', 'well_name', 'notes')
    date_hierarchy = 'start_date'
    filter_horizontal = ('tools',)
    inlines = [MobilizationTicketInline]

    fieldsets = (
        ('Contract Details', {
            'fields': ('contract_number', 'client_name', 'rig_name', 'well_name', 'status')
        }),
        ('Commercial Terms (USD)', {
            'fields': ('day_rate_usd', 'mob_fee_usd', 'demob_fee_usd', 'start_date', 'end_date')
        }),
        ('Tool Inventory Allocated', {
            'fields': ('tools', 'notes')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )

    @admin.display(description="Rental Days")
    def rental_days_display(self, obj):
        return f"{obj.calculate_rental_days()} days"

    @admin.display(description="Est. Total (USD)")
    def total_cost_display(self, obj):
        return f"${obj.calculate_total_rental_cost():,.2f}"


@admin.register(ToolInspectionCert)
class ToolInspectionCertAdmin(BaseAuditAdmin):
    list_display = (
        'certificate_number',
        'tool',
        'inspection_type',
        'inspection_agency',
        'test_date',
        'expiry_date',
        'result',
    )
    list_filter = ('inspection_type', 'result', 'inspection_agency', 'expiry_date')
    search_fields = ('certificate_number', 'tool__serial_number', 'inspection_agency', 'notes')
    date_hierarchy = 'test_date'
    raw_id_fields = ('tool',)

    fieldsets = (
        ('Inspection Information', {
            'fields': ('tool', 'certificate_number', 'inspection_agency', 'inspection_type')
        }),
        ('Test Validity & Result', {
            'fields': ('test_date', 'expiry_date', 'result', 'certificate_file', 'notes')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )


class MobilizationTicketAdminForm(forms.ModelForm):
    class Meta:
        model = MobilizationTicket
        fields = '__all__'

    def clean_tools(self):
        tools = self.cleaned_data.get('tools')
        status = self.cleaned_data.get('status')
        if status in [MobilizationTicket.TicketStatus.PREPARED, MobilizationTicket.TicketStatus.IN_TRANSIT, MobilizationTicket.TicketStatus.DELIVERED] and tools:
            for tool in tools:
                if not tool.is_inspection_valid:
                    raise forms.ValidationError(
                        f"Tool {tool.serial_number} cannot be mobilized: NDT inspection expired or missing."
                    )
                conflicts = tool.mobilization_tickets.filter(
                    status__in=[MobilizationTicket.TicketStatus.IN_TRANSIT, MobilizationTicket.TicketStatus.DELIVERED]
                )
                if self.instance.pk:
                    conflicts = conflicts.exclude(pk=self.instance.pk)
                if conflicts.exists():
                    other = conflicts.first()
                    raise forms.ValidationError(
                        f"Tool {tool.serial_number} is already dispatched on ticket {other.ticket_number} to {other.destination}."
                    )
        return tools


@admin.register(MobilizationTicket)
class MobilizationTicketAdmin(BaseAuditAdmin):
    form = MobilizationTicketAdminForm
    list_display = (
        'ticket_number',
        'contract',
        'origin',
        'destination',
        'driver_name',
        'truck_plate',
        'receiving_engineer',
        'status',
        'tools_count',
        'dispatch_date',
        'print_manifest',
    )
    list_filter = ('status', 'dispatch_date')
    search_fields = (
        'ticket_number',
        'contract__contract_number',
        'contract__client_name',
        'driver_name',
        'truck_plate',
        'receiving_engineer',
        'destination',
    )
    date_hierarchy = 'dispatch_date'
    filter_horizontal = ('tools',)
    raw_id_fields = ('contract',)

    fieldsets = (
        ('Ticket Information', {
            'fields': ('ticket_number', 'contract', 'status', 'dispatch_date')
        }),
        ('Route & Transit', {
            'fields': ('origin', 'destination', 'driver_name', 'driver_phone', 'truck_plate')
        }),
        ('Rig Site Acceptance', {
            'fields': ('receiving_engineer', 'tools', 'notes')
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at')
        }),
    )

    @admin.display(description="Tools Allocated")
    def tools_count(self, obj):
        return obj.tools.count()

    @admin.display(description="Manifest")
    def print_manifest(self, obj):
        url = reverse('drilling_rentals:ticket_print', kwargs={'pk': obj.pk})
        return format_html(
            '<a class="button" href="{}" target="_blank" style="padding:3px 10px; background:#253D4A; color:#fff; border-radius:6px; font-weight:600; text-decoration:none;">Print</a>',
            url
        )

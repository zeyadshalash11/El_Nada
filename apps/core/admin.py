from django.contrib import admin
from .models import Branch



class BaseAuditAdmin(admin.ModelAdmin):
    """Base ModelAdmin ensuring created_by and updated_by are populated automatically."""
    readonly_fields = ('created_by', 'updated_by', 'created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Branch)
class BranchAdmin(BaseAuditAdmin):
    list_display = ('code', 'name', 'phone', 'email', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('code', 'name', 'phone', 'email', 'address')
    date_hierarchy = 'created_at'
    ordering = ('code',)
    list_editable = ('is_active',)

    fieldsets = (
        ('Branch Identification', {
            'fields': ('code', 'name', 'is_active'),
        }),
        ('Contact & Location', {
            'fields': ('phone', 'email', 'address'),
        }),
        ('Audit Metadata', {
            'classes': ('collapse',),
            'fields': ('created_by', 'updated_by', 'created_at', 'updated_at'),
        }),
    )

    readonly_fields = ('created_at', 'updated_at')

    def save_model(self, request, obj, form, change):
        if not change and not obj.created_by:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

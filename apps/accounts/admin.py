from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User
from .forms import CustomUserCreationForm, CustomUserChangeForm


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    add_form = CustomUserCreationForm
    form = CustomUserChangeForm
    model = User

    list_display = ('username', 'email', 'first_name', 'last_name', 'role', 'branch', 'is_staff', 'is_active')
    list_filter = ('role', 'branch', 'is_staff', 'is_active')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'phone')
    ordering = ('username',)

    fieldsets = UserAdmin.fieldsets + (
        ('ERP Organization & Permissions', {
            'fields': ('role', 'branch', 'phone')
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('ERP Organization & Permissions', {
            'fields': ('email', 'first_name', 'last_name', 'role', 'branch', 'phone')
        }),
    )

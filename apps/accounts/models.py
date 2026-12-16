from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom Enterprise User model supporting RBAC roles and branch assignment.
    """
    class Role(models.TextChoices):
        ADMIN = 'ADMIN', 'System Administrator'
        ACCOUNTANT = 'ACCOUNTANT', 'Accountant / Financial Officer'
        SALES_AGENT = 'SALES_AGENT', 'Real Estate Sales Agent'
        SITE_ENGINEER = 'SITE_ENGINEER', 'Site Engineer / Supervisor'

    email = models.EmailField(
        unique=True,
        verbose_name="Email Address"
    )
    phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Phone Number"
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.ADMIN,
        verbose_name="User Role"
    )
    branch = models.ForeignKey(
        'core.Branch',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='users',
        verbose_name="Assigned Branch"
    )

    class Meta:
        verbose_name = "User"
        verbose_name_plural = "Users"
        ordering = ['username']

    def __str__(self) -> str:
        full_name = self.get_full_name()
        display = full_name if full_name else self.username
        return f"{display} ({self.get_role_display()})"

    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

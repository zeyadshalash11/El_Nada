from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    """
    Abstract base model providing self-updating created_at and updated_at fields.
    """
    created_at = models.DateTimeField(
        auto_now_add=True,
        db_index=True,
        verbose_name="Created At"
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Updated At"
    )

    class Meta:
        abstract = True
        ordering = ['-created_at']


class AuditModel(models.Model):
    """
    Abstract base model providing user audit trails for creation and modification.
    """
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_created",
        verbose_name="Created By"
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="%(app_label)s_%(class)s_updated",
        verbose_name="Updated By"
    )

    class Meta:
        abstract = True


class Branch(TimeStampedModel, AuditModel):
    """
    Physical or operational company branch (e.g. Headquarters, Regional Offices).
    """
    code = models.CharField(
        max_length=20,
        unique=True,
        db_index=True,
        verbose_name="Branch Code",
        help_text="Unique branch identifier (e.g., HQ-01, CAI-EAST)"
    )
    name = models.CharField(
        max_length=150,
        verbose_name="Branch Name"
    )
    address = models.TextField(
        blank=True,
        verbose_name="Branch Address"
    )
    phone = models.CharField(
        max_length=50,
        blank=True,
        verbose_name="Contact Phone"
    )
    email = models.EmailField(
        blank=True,
        verbose_name="Contact Email"
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name="Is Active",
        help_text="Designates whether this branch is currently operational"
    )

    class Meta:
        verbose_name = "Branch"
        verbose_name_plural = "Branches"
        ordering = ['code']
        indexes = [
            models.Index(fields=['code', 'is_active']),
        ]

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class BranchAwareModel(models.Model):
    """
    Abstract base model for domain entities restricted to or owned by a specific branch.
    """
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="%(app_label)s_%(class)s_branch",
        verbose_name="Branch"
    )

    class Meta:
        abstract = True

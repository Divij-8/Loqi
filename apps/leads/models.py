import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.ingestion.models import DataSource, ImportBatch
from apps.workspaces.models import Workspace


class Lead(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        IN_PROGRESS = "in_progress", "In progress"
        CONVERTED = "converted", "Converted"
        CLOSED = "closed", "Closed"
        ARCHIVED = "archived", "Archived"

    class QualificationStatus(models.TextChoices):
        NOT_ASSESSED = "not_assessed", "Not assessed"
        QUALIFIED = "qualified", "Qualified"
        UNQUALIFIED = "unqualified", "Unqualified"

    class VerificationStatus(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        INVALID = "invalid", "Invalid"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="leads",
    )
    company = models.ForeignKey(
        Company,
        db_column="company_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="leads",
    )
    contact = models.ForeignKey(
        Contact,
        db_column="contact_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="leads",
    )
    data_source = models.ForeignKey(
        DataSource,
        db_column="data_source_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="leads",
    )
    import_batch = models.ForeignKey(
        ImportBatch,
        db_column="import_batch_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="leads",
    )
    lead_status = models.CharField(
        max_length=11, choices=Status.choices, default=Status.NEW, db_default=Status.NEW
    )
    qualification_status = models.CharField(
        max_length=12,
        choices=QualificationStatus.choices,
        default=QualificationStatus.NOT_ASSESSED,
        db_default=QualificationStatus.NOT_ASSESSED,
    )
    qualification_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    verification_status = models.CharField(
        max_length=10,
        choices=VerificationStatus.choices,
        default=VerificationStatus.UNVERIFIED,
        db_default=VerificationStatus.UNVERIFIED,
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    last_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "leads"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    lead_status__in=("new", "in_progress", "converted", "closed", "archived")
                ),
                name="lead_status",
            ),
            models.CheckConstraint(
                condition=Q(qualification_status__in=("not_assessed", "qualified", "unqualified")),
                name="qualification_status",
            ),
            models.CheckConstraint(
                condition=Q(
                    verification_status__in=("unverified", "pending", "verified", "invalid")
                ),
                name="verification_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(qualification_score__isnull=True)
                    | (Q(qualification_score__gte=0) & Q(qualification_score__lte=100))
                ),
                name="ck_leads_qualification_score",
            ),
            models.UniqueConstraint(fields=["workspace", "id"], name="uq_leads_workspace_id"),
            models.UniqueConstraint(
                fields=["workspace", "contact"],
                condition=Q(contact__isnull=False),
                name="uq_leads_workspace_contact",
            ),
            models.UniqueConstraint(
                fields=["workspace", "company"],
                condition=Q(company__isnull=False, contact__isnull=True),
                name="uq_leads_workspace_company_without_contact",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "lead_status", "created_at"],
                name="ix_leads_workspace_status_created",
            ),
            models.Index(
                fields=["workspace", "qualification_status", "qualification_score"],
                name="ix_leads_workspace_qualification",
            ),
            models.Index(fields=["workspace", "created_at"], name="ix_leads_workspace_created"),
            models.Index(fields=["workspace", "updated_at"], name="ix_leads_workspace_updated"),
            models.Index(
                fields=["workspace", "data_source"], name="ix_leads_workspace_data_source"
            ),
        ]

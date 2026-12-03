import uuid

from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Lower
from django.utils import timezone

from apps.companies.models import Company
from apps.fields import PostgreSQLJSONField
from apps.ingestion.models import DataSource, ImportBatch
from apps.workspaces.models import Workspace


class Contact(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="contacts",
    )
    company = models.ForeignKey(
        Company,
        db_column="company_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="contacts",
    )
    first_name = models.CharField(max_length=120, null=True, blank=True)
    last_name = models.CharField(max_length=120, null=True, blank=True)
    full_name = models.CharField(max_length=250, null=True, blank=True)
    job_title = models.CharField(max_length=200, null=True, blank=True)
    department = models.CharField(max_length=120, null=True, blank=True)
    seniority = models.CharField(max_length=100, null=True, blank=True)
    business_email = models.CharField(max_length=320, null=True, blank=True)
    phone_number = models.CharField(max_length=50, null=True, blank=True)
    linkedin_url = models.CharField(max_length=2048, null=True, blank=True)
    source_data_source = models.ForeignKey(
        DataSource,
        db_column="source_data_source_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="contacts",
    )
    source_import_batch = models.ForeignKey(
        ImportBatch,
        db_column="source_import_batch_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="contacts",
    )
    source_record_id = models.CharField(max_length=500, null=True, blank=True)
    source_values = PostgreSQLJSONField(
        default=dict,
        db_default=Value({}, output_field=PostgreSQLJSONField()),
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "contacts"
        constraints = [
            models.UniqueConstraint(fields=["workspace", "id"], name="uq_contacts_workspace_id"),
            models.UniqueConstraint(
                fields=["workspace", "company", "id"],
                name="uq_contacts_workspace_company_id",
            ),
            models.UniqueConstraint(
                fields=["workspace", "source_data_source", "source_record_id"],
                condition=Q(source_data_source__isnull=False, source_record_id__isnull=False),
                name="uq_contacts_workspace_source_record",
            ),
            models.UniqueConstraint(
                F("workspace"),
                Lower("business_email"),
                condition=Q(business_email__isnull=False),
                name="uq_contacts_workspace_email",
            ),
        ]
        indexes = [
            models.Index(fields=["workspace", "company"], name="ix_contacts_workspace_company"),
            models.Index(
                fields=["workspace", "job_title", "department"],
                name="ix_contacts_workspace_title_department",
            ),
            models.Index(
                F("workspace"),
                Lower("department"),
                name="ix_contacts_workspace_department_ci",
            ),
        ]

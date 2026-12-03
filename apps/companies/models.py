import uuid

from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Lower
from django.utils import timezone

from apps.fields import PostgreSQLJSONField
from apps.ingestion.models import DataSource, ImportBatch
from apps.workspaces.models import Workspace


class Company(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="companies",
    )
    name = models.CharField(max_length=300)
    website = models.CharField(max_length=2048, null=True, blank=True)
    domain = models.CharField(max_length=255, null=True, blank=True)
    industry = models.CharField(max_length=150, null=True, blank=True)
    sub_industry = models.CharField(max_length=150, null=True, blank=True)
    employee_count = models.IntegerField(null=True, blank=True)
    company_size = models.CharField(max_length=50, null=True, blank=True)
    country = models.CharField(max_length=100, null=True, blank=True)
    state = models.CharField(max_length=100, null=True, blank=True)
    city = models.CharField(max_length=150, null=True, blank=True)
    address = models.CharField(max_length=1000, null=True, blank=True)
    linkedin_url = models.CharField(max_length=2048, null=True, blank=True)
    description = models.CharField(max_length=5000, null=True, blank=True)
    source_data_source = models.ForeignKey(
        DataSource,
        db_column="source_data_source_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="companies",
    )
    source_import_batch = models.ForeignKey(
        ImportBatch,
        db_column="source_import_batch_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="companies",
    )
    source_record_id = models.CharField(max_length=500, null=True, blank=True)
    source_values = PostgreSQLJSONField(
        default=dict,
        db_default=Value({}, output_field=PostgreSQLJSONField()),
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "companies"
        constraints = [
            models.UniqueConstraint(fields=["workspace", "id"], name="uq_companies_workspace_id"),
            models.UniqueConstraint(
                fields=["workspace", "source_data_source", "source_record_id"],
                condition=Q(source_data_source__isnull=False, source_record_id__isnull=False),
                name="uq_companies_workspace_source_record",
            ),
            models.UniqueConstraint(
                F("workspace"),
                Lower("domain"),
                condition=Q(domain__isnull=False),
                name="uq_companies_workspace_domain",
            ),
            models.CheckConstraint(
                condition=Q(employee_count__isnull=True) | Q(employee_count__gte=0),
                name="ck_companies_employee_count",
            ),
        ]
        indexes = [
            models.Index(fields=["workspace", "industry"], name="ix_companies_workspace_industry"),
            models.Index(
                fields=["workspace", "country", "state", "city"],
                name="ix_companies_workspace_location",
            ),
            models.Index(
                F("workspace"), Lower("industry"), name="ix_companies_workspace_industry_ci"
            ),
            models.Index(
                F("workspace"), Lower("country"), name="ix_companies_workspace_country_ci"
            ),
            models.Index(F("workspace"), Lower("state"), name="ix_companies_workspace_state_ci"),
            models.Index(F("workspace"), Lower("city"), name="ix_companies_workspace_city_ci"),
            models.Index(
                F("workspace"), Lower("company_size"), name="ix_companies_workspace_size_ci"
            ),
            models.Index(
                fields=["workspace", "employee_count"],
                name="ix_companies_workspace_employee_count",
            ),
        ]

import uuid

from django.db import models
from django.db.models import Q, Value
from django.utils import timezone

from apps.fields import PostgreSQLJSONField
from apps.workspaces.models import Workspace


class DataSource(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="data_sources",
    )
    name = models.CharField(max_length=150)
    provider = models.CharField(max_length=100)
    description = models.CharField(max_length=1000, null=True, blank=True)
    is_active = models.BooleanField(default=True, db_default=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "data_sources"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "id"], name="uq_data_sources_workspace_id"
            ),
            models.UniqueConstraint(
                fields=["workspace", "name"], name="uq_data_sources_workspace_name"
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "provider"], name="ix_data_sources_workspace_provider"
            )
        ]


class ImportBatch(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PROCESSING = "processing", "Processing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="import_batches",
    )
    data_source = models.ForeignKey(
        DataSource,
        db_column="data_source_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="import_batches",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.QUEUED,
        db_default=Status.QUEUED,
    )
    source_reference = models.CharField(max_length=500, null=True, blank=True)
    total_records = models.IntegerField(default=0, db_default=0)
    accepted_records = models.IntegerField(default=0, db_default=0)
    rejected_records = models.IntegerField(default=0, db_default=0)
    duplicate_records = models.IntegerField(default=0, db_default=0)
    row_results = PostgreSQLJSONField(
        default=list,
        db_default=Value([], output_field=PostgreSQLJSONField()),
    )
    idempotency_key = models.CharField(max_length=128, null=True, blank=True)
    request_fingerprint = models.CharField(max_length=64, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "import_batches"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=("queued", "processing", "completed", "failed")),
                name="import_batch_status",
            ),
            models.CheckConstraint(
                condition=(
                    Q(total_records__gte=0)
                    & Q(accepted_records__gte=0)
                    & Q(rejected_records__gte=0)
                    & Q(duplicate_records__gte=0)
                ),
                name="ck_import_batches_nonnegative_counts",
            ),
            models.CheckConstraint(
                condition=Q(
                    total_records__gte=(
                        models.F("accepted_records")
                        + models.F("rejected_records")
                        + models.F("duplicate_records")
                    )
                ),
                name="ck_import_batches_record_counts",
            ),
            models.UniqueConstraint(
                fields=["workspace", "id"], name="uq_import_batches_workspace_id"
            ),
            models.UniqueConstraint(
                fields=["workspace", "data_source", "id"],
                name="uq_import_batches_source_record",
            ),
            models.UniqueConstraint(
                fields=["workspace", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="uq_import_batches_workspace_idempotency_key",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "status", "created_at"],
                name="ix_import_batches_workspace_status_created",
            ),
        ]

import uuid

from django.db import connections, models, router, transaction
from django.utils import timezone


class Workspace(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    slug = models.CharField(max_length=100)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "workspaces"
        constraints = [
            models.UniqueConstraint(fields=["slug"], name="workspaces_slug_key")
        ]

    def delete(self, using=None, keep_parents=False):
        if self.pk is None:
            return super().delete(using=using, keep_parents=keep_parents)

        using = using or router.db_for_write(type(self), instance=self)
        if connections[using].vendor != "postgresql":
            return super().delete(using=using, keep_parents=keep_parents)

        from apps.companies.models import Company
        from apps.contacts.models import Contact
        from apps.custom_fields.models import CustomFieldValue
        from apps.ingestion.models import DataSource, ImportBatch
        from apps.leads.models import Lead
        from apps.scoring.models import LeadScore

        dependent_models = (
            CustomFieldValue,
            LeadScore,
            Lead,
            Contact,
            Company,
            ImportBatch,
            DataSource,
        )
        total_deleted = 0
        deleted_by_model = {}
        with transaction.atomic(using=using):
            for model in dependent_models:
                count, details = (
                    model._base_manager.using(using).filter(workspace_id=self.pk).delete()
                )
                total_deleted += count
                for label, amount in details.items():
                    deleted_by_model[label] = deleted_by_model.get(label, 0) + amount

            count, details = super().delete(using=using, keep_parents=keep_parents)
            total_deleted += count
            for label, amount in details.items():
                deleted_by_model[label] = deleted_by_model.get(label, 0) + amount

        return total_deleted, deleted_by_model


class APIKey(models.Model):
    id = models.CharField(max_length=32, primary_key=True)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="api_keys",
    )
    name = models.CharField(max_length=100)
    secret_hash = models.BinaryField(max_length=32)
    created_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "api_keys"
        indexes = [models.Index(fields=["workspace"], name="ix_api_keys_workspace_id")]

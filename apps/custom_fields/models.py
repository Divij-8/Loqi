import uuid

from django.db import models
from django.db.models import Q, Value
from django.db.models.functions import Length, Lower, Trim
from django.db.models.lookups import GreaterThan
from django.utils import timezone

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.fields import PostgreSQLJSONField
from apps.leads.models import Lead
from apps.workspaces.models import Workspace


class CustomFieldDefinition(models.Model):
    class EntityType(models.TextChoices):
        COMPANY = "company", "Company"
        CONTACT = "contact", "Contact"
        LEAD = "lead", "Lead"

    class FieldType(models.TextChoices):
        TEXT = "text", "Text"
        NUMBER = "number", "Number"
        BOOLEAN = "boolean", "Boolean"
        DATE = "date", "Date"
        JSON = "json", "JSON"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="custom_field_definitions",
    )
    entity_type = models.CharField(max_length=7, choices=EntityType.choices)
    field_key = models.CharField(max_length=100)
    label = models.CharField(max_length=150)
    field_type = models.CharField(max_length=7, choices=FieldType.choices)
    is_required = models.BooleanField(default=False, db_default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "custom_field_definitions"
        constraints = [
            models.CheckConstraint(
                condition=Q(entity_type__in=("company", "contact", "lead")),
                name="custom_field_entity",
            ),
            models.CheckConstraint(
                condition=Q(field_type__in=("text", "number", "boolean", "date", "json")),
                name="custom_field_type",
            ),
            models.CheckConstraint(
                condition=(
                    GreaterThan(Length(Trim("field_key")), Value(0))
                    & Q(field_key=Lower("field_key"))
                ),
                name="ck_custom_field_definitions_normalized_key",
            ),
            models.UniqueConstraint(
                fields=["workspace", "id"],
                name="uq_custom_field_definitions_workspace_id",
            ),
            models.UniqueConstraint(
                fields=["workspace", "entity_type", "field_key"],
                name="uq_custom_field_definitions_workspace_key",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "entity_type"],
                name="ix_custom_field_definitions_workspace_entity",
            )
        ]


class CustomFieldValue(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="custom_field_values",
    )
    custom_field_definition = models.ForeignKey(
        CustomFieldDefinition,
        db_column="custom_field_definition_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.DO_NOTHING,
        related_name="values",
    )
    company = models.ForeignKey(
        Company,
        db_column="company_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="custom_field_values",
    )
    contact = models.ForeignKey(
        Contact,
        db_column="contact_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="custom_field_values",
    )
    lead = models.ForeignKey(
        Lead,
        db_column="lead_id",
        db_constraint=False,
        db_index=False,
        null=True,
        blank=True,
        on_delete=models.DO_NOTHING,
        related_name="custom_field_values",
    )
    value_text = models.CharField(max_length=5000, null=True, blank=True)
    value_number = models.DecimalField(max_digits=18, decimal_places=6, null=True, blank=True)
    value_boolean = models.BooleanField(null=True, blank=True)
    value_date = models.DateField(null=True, blank=True)
    value_json = PostgreSQLJSONField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "custom_field_values"
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(company__isnull=False) & Q(contact__isnull=True) & Q(lead__isnull=True))
                    | (Q(company__isnull=True) & Q(contact__isnull=False) & Q(lead__isnull=True))
                    | (Q(company__isnull=True) & Q(contact__isnull=True) & Q(lead__isnull=False))
                ),
                name="ck_custom_field_values_single_target",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        Q(value_text__isnull=False)
                        & Q(value_number__isnull=True)
                        & Q(value_boolean__isnull=True)
                        & Q(value_date__isnull=True)
                        & Q(value_json__isnull=True)
                    )
                    | (
                        Q(value_text__isnull=True)
                        & Q(value_number__isnull=False)
                        & Q(value_boolean__isnull=True)
                        & Q(value_date__isnull=True)
                        & Q(value_json__isnull=True)
                    )
                    | (
                        Q(value_text__isnull=True)
                        & Q(value_number__isnull=True)
                        & Q(value_boolean__isnull=False)
                        & Q(value_date__isnull=True)
                        & Q(value_json__isnull=True)
                    )
                    | (
                        Q(value_text__isnull=True)
                        & Q(value_number__isnull=True)
                        & Q(value_boolean__isnull=True)
                        & Q(value_date__isnull=False)
                        & Q(value_json__isnull=True)
                    )
                    | (
                        Q(value_text__isnull=True)
                        & Q(value_number__isnull=True)
                        & Q(value_boolean__isnull=True)
                        & Q(value_date__isnull=True)
                        & Q(value_json__isnull=False)
                    )
                ),
                name="ck_custom_field_values_single_value",
            ),
            models.UniqueConstraint(
                fields=["workspace", "custom_field_definition", "company"],
                condition=Q(company__isnull=False),
                name="uq_custom_field_values_company",
            ),
            models.UniqueConstraint(
                fields=["workspace", "custom_field_definition", "contact"],
                condition=Q(contact__isnull=False),
                name="uq_custom_field_values_contact",
            ),
            models.UniqueConstraint(
                fields=["workspace", "custom_field_definition", "lead"],
                condition=Q(lead__isnull=False),
                name="uq_custom_field_values_lead",
            ),
        ]

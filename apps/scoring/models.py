import uuid

from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.fields import PostgreSQLJSONField
from apps.leads.models import Lead
from apps.workspaces.models import Workspace


class ScoringConfiguration(models.Model):
    workspace = models.OneToOneField(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="scoring_configuration",
    )
    medium_threshold = models.IntegerField(default=40, db_default=40)
    high_threshold = models.IntegerField(default=70, db_default=70)
    rules_revision = models.IntegerField(default=0, db_default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "scoring_configurations"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(medium_threshold__gte=0)
                    & Q(high_threshold__gt=models.F("medium_threshold"))
                    & Q(high_threshold__lte=100)
                ),
                name="ck_scoring_configurations_thresholds",
            )
        ]


class ScoringRule(models.Model):
    class Operator(models.TextChoices):
        EQUALS = "equals", "Equals"
        NOT_EQUALS = "not_equals", "Not equals"
        CONTAINS = "contains", "Contains"
        NOT_CONTAINS = "not_contains", "Not contains"
        GREATER_THAN = "greater_than", "Greater than"
        LESS_THAN = "less_than", "Less than"
        IN = "in", "In"
        NOT_IN = "not_in", "Not in"
        IS_EMPTY = "is_empty", "Is empty"
        IS_NOT_EMPTY = "is_not_empty", "Is not empty"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="scoring_rules",
    )
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=1000, null=True, blank=True)
    field_key = models.CharField(max_length=100)
    operator = models.CharField(max_length=12, choices=Operator.choices)
    comparison_value = PostgreSQLJSONField(null=True, blank=True)
    points = models.IntegerField()
    priority = models.IntegerField(default=100, db_default=100)
    is_active = models.BooleanField(default=True, db_default=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "scoring_rules"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    operator__in=(
                        "equals",
                        "not_equals",
                        "contains",
                        "not_contains",
                        "greater_than",
                        "less_than",
                        "in",
                        "not_in",
                        "is_empty",
                        "is_not_empty",
                    )
                ),
                name="scoring_operator",
            ),
            models.UniqueConstraint(
                fields=["workspace", "id"], name="uq_scoring_rules_workspace_id"
            ),
            models.UniqueConstraint(
                fields=["workspace", "name"], name="uq_scoring_rules_workspace_name"
            ),
            models.CheckConstraint(
                condition=Q(points__gte=0) & Q(points__lte=100),
                name="ck_scoring_rules_points",
            ),
            models.CheckConstraint(
                condition=Q(priority__gte=0),
                name="ck_scoring_rules_priority",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "is_active", "priority"],
                name="ix_scoring_rules_workspace_active_priority",
            )
        ]


class LeadScore(models.Model):
    class Category(models.TextChoices):
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        db_column="workspace_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="lead_scores",
    )
    lead = models.ForeignKey(
        Lead,
        db_column="lead_id",
        db_constraint=False,
        db_index=False,
        on_delete=models.CASCADE,
        related_name="score_snapshots",
    )
    score = models.IntegerField()
    category = models.CharField(max_length=6, choices=Category.choices)
    explanation = PostgreSQLJSONField()
    rules_revision = models.IntegerField()
    lead_updated_at = models.DateTimeField()
    company_updated_at = models.DateTimeField(null=True, blank=True)
    contact_updated_at = models.DateTimeField(null=True, blank=True)
    scored_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "lead_scores"
        constraints = [
            models.CheckConstraint(
                condition=Q(category__in=("high", "medium", "low")),
                name="score_category",
            ),
            models.UniqueConstraint(
                fields=["workspace", "lead"], name="uq_lead_scores_workspace_lead"
            ),
            models.CheckConstraint(
                condition=Q(score__gte=0) & Q(score__lte=100),
                name="ck_lead_scores_score",
            ),
        ]
        indexes = [
            models.Index(
                fields=["workspace", "category", "score"],
                name="ix_lead_scores_workspace_category_score",
            )
        ]

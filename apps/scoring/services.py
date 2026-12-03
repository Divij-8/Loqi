from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db.models import (
    Case,
    DateTimeField,
    F,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.utils import timezone

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.leads.models import Lead
from apps.scoring.engine import (
    MAX_ACTIVE_RULES,
    MAX_RULES_PER_WORKSPACE,
    MAX_SCORE,
    RuleValidationError,
    ScoringField,
    ScoringOperator,
    classify_score,
    evaluate_rule,
    validate_comparison,
)
from apps.scoring.models import LeadScore, ScoringConfiguration, ScoringRule
from apps.workspaces.models import Workspace

DEFAULT_MEDIUM_THRESHOLD = 40
DEFAULT_HIGH_THRESHOLD = 70


class ScoringWorkspaceNotFound(Exception):
    pass


class ScoringRuleNotFound(Exception):
    pass


class ScoringLeadNotFound(Exception):
    pass


class ScoringRuleLimitExceeded(Exception):
    pass


class ScoringPointsLimitExceeded(Exception):
    pass


class ScoringConfigurationError(Exception):
    pass


class ThresholdValidationError(ValueError):
    pass


@dataclass(frozen=True)
class ScoreContext:
    config: ScoringConfiguration
    rules: list[ScoringRule]


@dataclass(frozen=True)
class LatestScore:
    score: LeadScore
    stale: bool


def list_rules(workspace_id: UUID) -> list[ScoringRule]:
    return list(ScoringRule.objects.filter(workspace_id=workspace_id).order_by("priority", "id"))


def create_rule(
    workspace_id: UUID,
    *,
    name: str,
    description: str | None,
    field: ScoringField,
    operator: ScoringOperator,
    value: Any,
    points: int,
    priority: int,
    is_active: bool,
) -> ScoringRule:
    _lock_workspace(workspace_id)
    if ScoringRule.objects.filter(workspace_id=workspace_id).count() >= MAX_RULES_PER_WORKSPACE:
        raise ScoringRuleLimitExceeded

    normalized_name = _normalize_rule_name(name)
    normalized_value = _validated_comparison(field, operator, value)
    _check_active_points(workspace_id, points if is_active else 0)
    rule = ScoringRule.objects.create(
        workspace_id=workspace_id,
        name=normalized_name,
        description=_normalize_description(description),
        field_key=field.value,
        operator=operator.value,
        comparison_value=normalized_value,
        points=points,
        priority=priority,
        is_active=is_active,
    )
    _bump_rules_revision(workspace_id)
    return rule


def update_rule(
    workspace_id: UUID,
    rule_id: UUID,
    updates: dict[str, Any],
) -> ScoringRule:
    _lock_workspace(workspace_id)
    rule = (
        ScoringRule.objects.select_for_update()
        .filter(workspace_id=workspace_id, pk=rule_id)
        .first()
    )
    if rule is None:
        raise ScoringRuleNotFound

    name = updates.get("name", rule.name)
    description = updates.get("description", rule.description)
    field = updates.get("field", ScoringField(rule.field_key))
    operator = updates.get("operator", ScoringOperator(rule.operator))
    value = updates.get("value", rule.comparison_value)
    points = updates.get("points", rule.points)
    priority = updates.get("priority", rule.priority)
    is_active = updates.get("is_active", rule.is_active)

    if any(
        updates.get(key) is None
        for key in ("name", "field", "operator", "points", "priority", "is_active")
        if key in updates
    ):
        raise RuleValidationError("Rule fields cannot be null")

    normalized_name = _normalize_rule_name(name)
    normalized_description = _normalize_description(description)
    normalized_value = _validated_comparison(field, operator, value)
    _check_active_points(
        workspace_id,
        points if is_active else 0,
        excluding_rule_id=rule.pk,
    )

    changes = {
        "name": normalized_name,
        "description": normalized_description,
        "field_key": field.value,
        "operator": operator.value,
        "comparison_value": normalized_value,
        "points": points,
        "priority": priority,
        "is_active": is_active,
    }
    changed = any(getattr(rule, key) != value for key, value in changes.items())
    if changed:
        for key, value in changes.items():
            setattr(rule, key, value)
        rule.save(
            update_fields=[
                *changes.keys(),
                "updated_at",
            ]
        )
        _bump_rules_revision(workspace_id)
    return rule


def delete_rule(workspace_id: UUID, rule_id: UUID) -> None:
    _lock_workspace(workspace_id)
    rule = (
        ScoringRule.objects.select_for_update()
        .filter(workspace_id=workspace_id, pk=rule_id)
        .first()
    )
    if rule is None:
        raise ScoringRuleNotFound
    rule.delete()
    _bump_rules_revision(workspace_id)


def get_configuration(workspace_id: UUID) -> dict[str, int]:
    config = ScoringConfiguration.objects.filter(workspace_id=workspace_id).first()
    if config is None:
        return {
            "medium_threshold": DEFAULT_MEDIUM_THRESHOLD,
            "high_threshold": DEFAULT_HIGH_THRESHOLD,
        }
    return {
        "medium_threshold": config.medium_threshold,
        "high_threshold": config.high_threshold,
    }


def update_configuration(
    workspace_id: UUID,
    *,
    medium_threshold: int,
    high_threshold: int,
) -> ScoringConfiguration:
    _lock_workspace(workspace_id)
    _validate_thresholds(medium_threshold, high_threshold)
    config = _ensure_configuration(workspace_id)
    if config.medium_threshold != medium_threshold or config.high_threshold != high_threshold:
        config.medium_threshold = medium_threshold
        config.high_threshold = high_threshold
        config.rules_revision += 1
        config.save(
            update_fields=[
                "medium_threshold",
                "high_threshold",
                "rules_revision",
                "updated_at",
            ]
        )
    return config


def score_one(workspace_id: UUID, lead_id: UUID) -> LeadScore:
    _lock_workspace(workspace_id)
    context = _load_score_context(workspace_id)
    lead = (
        Lead.objects.select_related("company", "contact")
        .filter(workspace_id=workspace_id, pk=lead_id)
        .first()
    )
    if lead is None:
        raise ScoringLeadNotFound
    company, contact = _workspace_associations(lead, workspace_id)
    existing = LeadScore.objects.filter(workspace_id=workspace_id, lead_id=lead_id).first()
    return _score_records(
        workspace_id,
        [(lead, company, contact)],
        context,
        {lead_id: existing} if existing is not None else {},
    )[0]


def score_batch(
    workspace_id: UUID,
    *,
    limit: int,
    stale_only: bool,
) -> list[LeadScore]:
    _lock_workspace(workspace_id)
    context = _load_score_context(workspace_id)
    queryset = Lead.objects.filter(workspace_id=workspace_id)
    if stale_only:
        queryset = _stale_leads(queryset, workspace_id, context.config.rules_revision)
    leads = list(queryset.select_related("company", "contact").order_by("created_at", "id")[:limit])
    if not leads:
        return []

    lead_ids = [lead.pk for lead in leads]
    existing_scores = {
        score.lead_id: score
        for score in LeadScore.objects.filter(
            workspace_id=workspace_id,
            lead_id__in=lead_ids,
        )
    }
    records = [(lead, *_workspace_associations(lead, workspace_id)) for lead in leads]
    return _score_records(workspace_id, records, context, existing_scores)


def latest_score(workspace_id: UUID, lead_id: UUID) -> LatestScore | None:
    score = LeadScore.objects.filter(workspace_id=workspace_id, lead_id=lead_id).first()
    lead = (
        Lead.objects.select_related("company", "contact")
        .filter(workspace_id=workspace_id, pk=lead_id)
        .first()
    )
    if score is None or lead is None:
        return None

    company, contact = _workspace_associations(lead, workspace_id)
    revision = _current_revision(workspace_id)
    return LatestScore(score, _is_stale(score, lead, company, contact, revision))


def _score_records(
    workspace_id: UUID,
    records: Sequence[tuple[Lead, Company | None, Contact | None]],
    context: ScoreContext,
    existing_scores: dict[UUID, LeadScore],
) -> list[LeadScore]:
    results = []
    for lead, company, contact in records:
        explanations = [evaluate_rule(rule, lead, company, contact) for rule in context.rules]
        score_value = sum(item["points_awarded"] for item in explanations)
        category = classify_score(
            score_value,
            context.config.medium_threshold,
            context.config.high_threshold,
        )
        qualification_status = (
            Lead.QualificationStatus.UNQUALIFIED
            if category == LeadScore.Category.LOW
            else Lead.QualificationStatus.QUALIFIED
        )
        decimal_score = Decimal(score_value)
        if (
            lead.qualification_score != decimal_score
            or lead.qualification_status != qualification_status
        ):
            lead.qualification_score = decimal_score
            lead.qualification_status = qualification_status
            lead.save(
                update_fields=[
                    "qualification_score",
                    "qualification_status",
                    "updated_at",
                ]
            )

        score_record = existing_scores.get(lead.pk)
        now = timezone.now()
        values = {
            "score": score_value,
            "category": category,
            "explanation": explanations,
            "rules_revision": context.config.rules_revision,
            "lead_updated_at": lead.updated_at,
            "company_updated_at": company.updated_at if company is not None else None,
            "contact_updated_at": contact.updated_at if contact is not None else None,
            "scored_at": now,
        }
        if score_record is None:
            score_record = LeadScore.objects.create(
                workspace_id=workspace_id,
                lead_id=lead.pk,
                **values,
            )
        else:
            for key, value in values.items():
                setattr(score_record, key, value)
            score_record.save(update_fields=list(values))
        results.append(score_record)
    return results


def _load_score_context(workspace_id: UUID) -> ScoreContext:
    config = _ensure_configuration(workspace_id)
    rules = list(
        ScoringRule.objects.filter(workspace_id=workspace_id, is_active=True).order_by(
            "priority", "id"
        )
    )
    if len(rules) > MAX_ACTIVE_RULES or sum(rule.points for rule in rules) > MAX_SCORE:
        raise ScoringConfigurationError("Active rule points exceed the configured score range")
    for rule in rules:
        try:
            validate_comparison(
                ScoringField(rule.field_key),
                ScoringOperator(rule.operator),
                rule.comparison_value,
            )
        except (ValueError, KeyError) as exc:
            raise ScoringConfigurationError(
                f"Scoring rule {rule.name!r} has an invalid configuration"
            ) from exc
    return ScoreContext(config=config, rules=rules)


def _stale_leads(queryset, workspace_id: UUID, revision: int):
    score_rows = LeadScore.objects.filter(
        workspace_id=workspace_id,
        lead_id=OuterRef("pk"),
    )
    queryset = queryset.annotate(
        _score_revision=Subquery(score_rows.values("rules_revision")[:1]),
        _score_lead_updated_at=Subquery(score_rows.values("lead_updated_at")[:1]),
        _score_company_updated_at=Subquery(score_rows.values("company_updated_at")[:1]),
        _score_contact_updated_at=Subquery(score_rows.values("contact_updated_at")[:1]),
        _expected_company_updated_at=Case(
            When(company__workspace_id=workspace_id, then=F("company__updated_at")),
            default=Value(None, output_field=DateTimeField()),
            output_field=DateTimeField(),
        ),
        _expected_contact_updated_at=Case(
            When(contact__workspace_id=workspace_id, then=F("contact__updated_at")),
            default=Value(None, output_field=DateTimeField()),
            output_field=DateTimeField(),
        ),
    )
    stale = (
        Q(_score_revision__isnull=True)
        | ~Q(_score_revision=revision)
        | ~Q(_score_lead_updated_at=F("updated_at"))
        | _timestamp_is_distinct("_score_company_updated_at", "_expected_company_updated_at")
        | _timestamp_is_distinct("_score_contact_updated_at", "_expected_contact_updated_at")
    )
    return queryset.filter(stale)


def _timestamp_is_distinct(score_field: str, current_field: str) -> Q:
    score_null = {f"{score_field}__isnull": True}
    current_null = {f"{current_field}__isnull": True}
    both_values_differ = Q(**{score_field: F(current_field)})
    return (
        (Q(**score_null) & ~Q(**current_null))
        | (~Q(**score_null) & Q(**current_null))
        | (~Q(**score_null) & ~Q(**current_null) & ~both_values_differ)
    )


def _workspace_associations(
    lead: Lead, workspace_id: UUID
) -> tuple[Company | None, Contact | None]:
    company = (
        lead.company if lead.company_id and lead.company.workspace_id == workspace_id else None
    )
    contact = (
        lead.contact if lead.contact_id and lead.contact.workspace_id == workspace_id else None
    )
    return company, contact


def _is_stale(
    score: LeadScore,
    lead: Lead,
    company: Company | None,
    contact: Contact | None,
    revision: int,
) -> bool:
    return any(
        (
            score.rules_revision != revision,
            score.lead_updated_at != lead.updated_at,
            score.company_updated_at != (company.updated_at if company is not None else None),
            score.contact_updated_at != (contact.updated_at if contact is not None else None),
        )
    )


def _current_revision(workspace_id: UUID) -> int:
    return (
        ScoringConfiguration.objects.filter(workspace_id=workspace_id)
        .values_list("rules_revision", flat=True)
        .first()
        or 0
    )


def _lock_workspace(workspace_id: UUID) -> Workspace:
    workspace = Workspace.objects.select_for_update().filter(pk=workspace_id).first()
    if workspace is None:
        raise ScoringWorkspaceNotFound
    return workspace


def _ensure_configuration(workspace_id: UUID) -> ScoringConfiguration:
    config, _created = ScoringConfiguration.objects.get_or_create(
        workspace_id=workspace_id,
        defaults={
            "medium_threshold": DEFAULT_MEDIUM_THRESHOLD,
            "high_threshold": DEFAULT_HIGH_THRESHOLD,
            "rules_revision": 0,
        },
    )
    return config


def _bump_rules_revision(workspace_id: UUID) -> None:
    config = _ensure_configuration(workspace_id)
    config.rules_revision += 1
    config.save(update_fields=["rules_revision", "updated_at"])


def _check_active_points(
    workspace_id: UUID,
    new_points: int,
    *,
    excluding_rule_id: UUID | None = None,
) -> None:
    queryset = ScoringRule.objects.filter(workspace_id=workspace_id, is_active=True)
    if excluding_rule_id is not None:
        queryset = queryset.exclude(pk=excluding_rule_id)
    active_points = queryset.aggregate(total=Sum("points"))["total"] or 0
    if active_points + new_points > MAX_SCORE:
        raise ScoringPointsLimitExceeded


def _validate_thresholds(medium_threshold: int, high_threshold: int) -> None:
    if not 0 <= medium_threshold < high_threshold <= 100:
        raise ThresholdValidationError(
            "Thresholds must satisfy 0 <= medium_threshold < high_threshold <= 100"
        )


def _validated_comparison(
    field: ScoringField,
    operator: ScoringOperator,
    value: Any,
) -> Any:
    if not isinstance(field, ScoringField) or not isinstance(operator, ScoringOperator):
        raise RuleValidationError("Rule field and operator are required")
    try:
        return validate_comparison(field, operator, value)
    except RuleValidationError:
        raise
    except (TypeError, ValueError) as exc:
        raise RuleValidationError(str(exc)) from exc


def _normalize_rule_name(name: str) -> str:
    if not isinstance(name, str):
        raise RuleValidationError("Rule name must be a string")
    normalized = " ".join(name.split())
    if not normalized:
        raise RuleValidationError("Rule name must not be empty")
    return normalized


def _normalize_description(description: str | None) -> str | None:
    if description is not None and not isinstance(description, str):
        raise RuleValidationError("Rule description must be a string")
    return " ".join(description.split()) if description is not None else None

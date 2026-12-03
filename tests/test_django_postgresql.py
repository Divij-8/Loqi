import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import IntegrityError, connection, connections, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.custom_fields.models import CustomFieldDefinition, CustomFieldValue
from apps.ingestion.models import DataSource, ImportBatch
from apps.leads.models import Lead
from apps.scoring.models import LeadScore, ScoringConfiguration, ScoringRule
from apps.workspaces.models import APIKey, Workspace

pytestmark = pytest.mark.django_db(transaction=True)


def _require_postgresql() -> None:
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL runtime verification requires an isolated PostgreSQL test DB.")


def _create_workspace(name: str) -> tuple[Workspace, str]:
    suffix = uuid.uuid4().hex
    workspace = Workspace.objects.create(name=name, slug=f"{name}-{suffix}")
    secret = f"stage8-{suffix}"
    key_id = uuid.uuid4().hex
    APIKey.objects.create(
        id=key_id,
        workspace=workspace,
        name="Stage 8 test key",
        secret_hash=hashlib.sha256(secret.encode("utf-8")).digest(),
    )
    return workspace, f"lq_live_{key_id}_{secret}"


def test_postgresql_raw_sql_rejects_cross_workspace_lead_relationships() -> None:
    _require_postgresql()
    workspace_one, _ = _create_workspace("pg-owner")
    workspace_two, _ = _create_workspace("pg-foreign")
    company_one = Company.objects.create(workspace=workspace_one, name="Owner company")
    company_two = Company.objects.create(workspace=workspace_two, name="Foreign company")
    contact_one = Contact.objects.create(workspace=workspace_one, company=company_one)
    lead = Lead.objects.create(
        workspace=workspace_one,
        company=company_one,
        contact=contact_one,
    )

    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(
            "UPDATE leads SET company_id = %s WHERE id = %s",
            [company_two.pk, lead.pk],
        )

    assert Lead.objects.get(pk=lead.pk).company_id == company_one.pk


def test_postgresql_workspace_delete_cascades_through_owned_records() -> None:
    _require_postgresql()
    workspace, _ = _create_workspace("pg-cascade")
    source = DataSource.objects.create(workspace=workspace, name="CSV", provider="csv")
    batch = ImportBatch.objects.create(workspace=workspace, data_source=source)
    company = Company.objects.create(
        workspace=workspace,
        name="Cascade company",
        source_data_source=source,
        source_import_batch=batch,
    )
    contact = Contact.objects.create(workspace=workspace, company=company)
    lead = Lead.objects.create(
        workspace=workspace,
        company=company,
        contact=contact,
        data_source=source,
        import_batch=batch,
    )
    config = ScoringConfiguration.objects.create(workspace=workspace)
    rule = ScoringRule.objects.create(
        workspace=workspace,
        name="Cascade rule",
        field_key="company.industry",
        operator=ScoringRule.Operator.EQUALS,
        comparison_value="Software",
        points=10,
    )
    score = LeadScore.objects.create(
        workspace=workspace,
        lead=lead,
        score=10,
        category=LeadScore.Category.LOW,
        explanation=[],
        rules_revision=config.rules_revision,
        lead_updated_at=lead.updated_at,
    )

    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM workspaces WHERE id = %s", [workspace.pk])

    assert not APIKey.objects.filter(workspace_id=workspace.pk).exists()
    assert not DataSource.objects.filter(pk=source.pk).exists()
    assert not ImportBatch.objects.filter(pk=batch.pk).exists()
    assert not Company.objects.filter(pk=company.pk).exists()
    assert not Contact.objects.filter(pk=contact.pk).exists()
    assert not Lead.objects.filter(pk=lead.pk).exists()
    assert not ScoringConfiguration.objects.filter(pk=workspace.pk).exists()
    assert not ScoringRule.objects.filter(pk=rule.pk).exists()
    assert not LeadScore.objects.filter(pk=score.pk).exists()


def test_postgresql_transaction_rollback_leaves_no_workspace() -> None:
    _require_postgresql()
    slug = f"pg-rollback-{uuid.uuid4().hex}"

    with pytest.raises(RuntimeError, match="force rollback"), transaction.atomic():
        Workspace.objects.create(name="Rollback", slug=slug)
        raise RuntimeError("force rollback")

    assert not Workspace.objects.filter(slug=slug).exists()


def test_postgresql_json_fields_round_trip_native_values() -> None:
    _require_postgresql()
    workspace, _ = _create_workspace("pg-json")
    default_company_id = uuid.uuid4()
    default_batch_id = uuid.uuid4()
    created_at = timezone.now()
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO companies (id, workspace_id, name, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s) RETURNING source_values",
            [default_company_id, workspace.pk, "JSON default", created_at, created_at],
        )
        company_default = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO import_batches (id, workspace_id, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s) RETURNING row_results",
            [default_batch_id, workspace.pk, created_at, created_at],
        )
        batch_default = cursor.fetchone()[0]
    company = Company.objects.create(
        workspace=workspace,
        name="JSON company",
        source_values={"tags": ["first", "second"]},
    )
    definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="metadata",
        label="Metadata",
        field_type=CustomFieldDefinition.FieldType.JSON,
    )
    value = CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=definition,
        company=company,
        value_json=[{"verified": True}],
    )

    company.refresh_from_db()
    value.refresh_from_db()

    assert company_default == {}
    assert batch_default == []
    assert company.source_values == {"tags": ["first", "second"]}
    assert value.value_json == [{"verified": True}]


def test_postgresql_serializes_concurrent_scoring_rule_updates() -> None:
    _require_postgresql()
    workspace, api_key = _create_workspace("pg-scoring-lock")
    barrier = Barrier(2)

    def create_rule(name: str) -> int:
        connections.close_all()
        try:
            barrier.wait(timeout=10)
            client = APIClient()
            response = client.post(
                "/api/v1/scoring/rules",
                {
                    "name": name,
                    "field": "company.industry",
                    "operator": "equals",
                    "value": "Software",
                    "points": 60,
                    "priority": 100,
                    "is_active": True,
                },
                format="json",
                HTTP_AUTHORIZATION=f"Bearer {api_key}",
            )
            return response.status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(executor.map(create_rule, ("Concurrent A", "Concurrent B")))

    assert sorted(statuses) == [201, 422]
    rules = ScoringRule.objects.filter(workspace=workspace, is_active=True)
    assert rules.count() == 1
    assert sum(rules.values_list("points", flat=True)) == 60

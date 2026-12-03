import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.custom_fields.models import CustomFieldDefinition, CustomFieldValue
from apps.ingestion.models import DataSource, ImportBatch
from apps.leads.models import Lead
from apps.scoring.models import LeadScore, ScoringConfiguration, ScoringRule
from apps.workspaces.models import APIKey, Workspace


def _assert_integrity_error(write) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        write()


@pytest.mark.django_db
def test_all_models_persist_with_existing_table_fields_and_relationships() -> None:
    workspace = Workspace.objects.create(name="Example", slug="example")
    api_key = APIKey.objects.create(
        id="a" * 32,
        workspace=workspace,
        name="Integration",
        secret_hash=b"x" * 32,
    )
    source = DataSource.objects.create(
        workspace=workspace,
        name="Sample source",
        provider="sample",
    )
    batch = ImportBatch.objects.create(
        workspace=workspace,
        data_source=source,
        total_records=1,
        accepted_records=1,
        row_results=[{"row_number": 2, "status": "accepted"}],
    )
    company = Company.objects.create(
        workspace=workspace,
        name="Example Company",
        domain="example.test",
        employee_count=25,
        source_data_source=source,
        source_import_batch=batch,
        source_record_id="company-1",
        source_values={"company.name": " Example Company "},
    )
    contact = Contact.objects.create(
        workspace=workspace,
        company=company,
        full_name="Avery Example",
        business_email="avery@example.test",
        source_data_source=source,
        source_import_batch=batch,
        source_record_id="contact-1",
    )
    lead = Lead.objects.create(
        workspace=workspace,
        company=company,
        contact=contact,
        data_source=source,
        import_batch=batch,
        qualification_score=Decimal("65.25"),
    )
    definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="segment",
        label="Segment",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    field_value = CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=definition,
        company=company,
        value_text="Enterprise",
    )
    number_definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="employee_total",
        label="Employee total",
        field_type=CustomFieldDefinition.FieldType.NUMBER,
    )
    number_value = CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=number_definition,
        company=company,
        value_number=Decimal("12.345678"),
    )
    json_definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="provider_metadata",
        label="Provider metadata",
        field_type=CustomFieldDefinition.FieldType.JSON,
    )
    json_value = CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=json_definition,
        company=company,
        value_json={"source": "sample", "verified": True},
    )
    configuration = ScoringConfiguration.objects.create(workspace=workspace)
    rule = ScoringRule.objects.create(
        workspace=workspace,
        name="Industry",
        field_key="company.industry",
        operator=ScoringRule.Operator.EQUALS,
        comparison_value="Software",
        points=25,
    )
    score = LeadScore.objects.create(
        workspace=workspace,
        lead=lead,
        score=25,
        category=LeadScore.Category.LOW,
        explanation=[{"rule_id": str(rule.id), "matched": True}],
        rules_revision=0,
        lead_updated_at=lead.updated_at,
    )

    persisted_company = Company.objects.get(pk=company.pk)
    persisted_contact = Contact.objects.get(pk=contact.pk)
    persisted_lead = Lead.objects.get(pk=lead.pk)
    persisted_batch = ImportBatch.objects.get(pk=batch.pk)

    assert isinstance(workspace.pk, uuid.UUID)
    assert isinstance(company.pk, uuid.UUID)
    assert api_key.secret_hash == b"x" * 32
    assert persisted_company.source_values == {"company.name": " Example Company "}
    assert persisted_contact.company_id == company.id
    assert persisted_lead.qualification_score == Decimal("65.25")
    assert persisted_batch.row_results == [{"row_number": 2, "status": "accepted"}]
    assert field_value.value_text == "Enterprise"
    assert number_value.value_number == Decimal("12.345678")
    assert json_value.value_json == {"source": "sample", "verified": True}
    assert configuration.medium_threshold == 40
    assert configuration.high_threshold == 70
    assert score.explanation[0]["rule_id"] == str(rule.id)
    assert timezone.is_aware(persisted_company.created_at)


@pytest.mark.django_db
def test_optional_fields_defaults_and_updated_timestamp_behavior() -> None:
    workspace = Workspace.objects.create(name="Defaults", slug="defaults")
    source = DataSource.objects.create(
        workspace=workspace,
        name="Source",
        provider="sample",
    )
    batch = ImportBatch.objects.create(workspace=workspace, data_source=source)
    company = Company.objects.create(workspace=workspace, name="Name only")
    contact = Contact.objects.create(workspace=workspace)
    lead = Lead.objects.create(workspace=workspace)

    assert source.is_active is True
    assert batch.status == ImportBatch.Status.QUEUED
    assert batch.total_records == batch.accepted_records == batch.rejected_records == 0
    assert batch.duplicate_records == 0
    assert batch.row_results == []
    assert company.domain is None
    assert company.source_values == {}
    assert contact.company_id is None
    assert contact.business_email is None
    assert lead.company_id is None
    assert lead.contact_id is None
    assert lead.lead_status == Lead.Status.NEW
    assert lead.qualification_status == Lead.QualificationStatus.NOT_ASSESSED
    assert lead.verification_status == Lead.VerificationStatus.UNVERIFIED

    Company.objects.filter(pk=company.pk).update(
        updated_at=timezone.now() - timedelta(days=1)
    )
    company.refresh_from_db()
    previous_updated_at = company.updated_at
    company.name = "Updated name"
    company.save()
    company.refresh_from_db()

    assert company.updated_at > previous_updated_at


@pytest.mark.django_db
def test_workspace_scoped_uniqueness_and_partial_indexes() -> None:
    workspace = Workspace.objects.create(name="Unique", slug="unique")
    other_workspace = Workspace.objects.create(name="Other", slug="other")
    company = Company.objects.create(
        workspace=workspace,
        name="First",
        domain="Example.Test",
    )
    Company.objects.create(workspace=other_workspace, name="Other", domain="example.test")
    _assert_integrity_error(
        lambda: Company.objects.create(
            workspace=workspace,
            name="Duplicate domain",
            domain="example.test",
        )
    )
    Company.objects.create(workspace=workspace, name="No domain one")
    Company.objects.create(workspace=workspace, name="No domain two")

    Contact.objects.create(workspace=workspace, business_email="person@example.test")
    Contact.objects.create(workspace=other_workspace, business_email="PERSON@example.test")
    _assert_integrity_error(
        lambda: Contact.objects.create(
            workspace=workspace,
            business_email="PERSON@example.test",
        )
    )

    source = DataSource.objects.create(
        workspace=workspace,
        name="Unique source",
        provider="sample",
    )
    batch = ImportBatch.objects.create(
        workspace=workspace,
        data_source=source,
        idempotency_key="request-1",
    )
    _assert_integrity_error(
        lambda: ImportBatch.objects.create(
            workspace=workspace,
            data_source=source,
            idempotency_key="request-1",
        )
    )
    ImportBatch.objects.create(workspace=workspace, data_source=source)

    definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="industry",
        label="Industry",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    _assert_integrity_error(
        lambda: CustomFieldDefinition.objects.create(
            workspace=workspace,
            entity_type=CustomFieldDefinition.EntityType.COMPANY,
            field_key="industry",
            label="Duplicate",
            field_type=CustomFieldDefinition.FieldType.TEXT,
        )
    )
    assert batch.id is not None
    assert company.id is not None
    assert definition.id is not None


@pytest.mark.django_db
def test_check_constraints_reject_invalid_values_and_typed_field_shapes() -> None:
    workspace = Workspace.objects.create(name="Checks", slug="checks")
    _assert_integrity_error(
        lambda: Company.objects.create(
            workspace=workspace,
            name="Invalid count",
            employee_count=-1,
        )
    )
    _assert_integrity_error(
        lambda: CustomFieldDefinition.objects.create(
            workspace=workspace,
            entity_type=CustomFieldDefinition.EntityType.COMPANY,
            field_key="UPPERCASE",
            label="Invalid key",
            field_type=CustomFieldDefinition.FieldType.TEXT,
        )
    )
    _assert_integrity_error(
        lambda: ImportBatch.objects.create(
            workspace=workspace,
            total_records=-1,
        )
    )
    _assert_integrity_error(
        lambda: ImportBatch.objects.create(
            workspace=workspace,
            total_records=1,
            accepted_records=1,
            rejected_records=1,
        )
    )
    _assert_integrity_error(
        lambda: Lead.objects.create(workspace=workspace, lead_status="invalid")
    )
    _assert_integrity_error(
        lambda: Lead.objects.create(workspace=workspace, qualification_score=Decimal("100.01"))
    )
    _assert_integrity_error(
        lambda: ScoringConfiguration.objects.create(
            workspace=workspace,
            medium_threshold=70,
            high_threshold=70,
        )
    )
    _assert_integrity_error(
        lambda: ScoringRule.objects.create(
            workspace=workspace,
            name="Too many points",
            field_key="company.industry",
            operator=ScoringRule.Operator.EQUALS,
            points=101,
        )
    )
    _assert_integrity_error(
        lambda: CustomFieldValue.objects.create(
            workspace=workspace,
            custom_field_definition_id=uuid.uuid4(),
            value_text="No target",
        )
    )


@pytest.mark.django_db
def test_workspace_deletion_cascades_through_owned_rows() -> None:
    workspace = Workspace.objects.create(name="Cascade", slug="cascade")
    source = DataSource.objects.create(workspace=workspace, name="Source", provider="sample")
    batch = ImportBatch.objects.create(workspace=workspace, data_source=source)
    company = Company.objects.create(workspace=workspace, name="Company")
    contact = Contact.objects.create(workspace=workspace, company=company)
    lead = Lead.objects.create(workspace=workspace, company=company, contact=contact)
    definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="tier",
        label="Tier",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    custom_field_value = CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=definition,
        company=company,
        value_text="A",
    )
    configuration = ScoringConfiguration.objects.create(workspace=workspace)
    rule = ScoringRule.objects.create(
        workspace=workspace,
        name="Rule",
        field_key="company.name",
        operator=ScoringRule.Operator.EQUALS,
        points=10,
    )
    score = LeadScore.objects.create(
        workspace=workspace,
        lead=lead,
        score=10,
        category=LeadScore.Category.LOW,
        explanation=[],
        rules_revision=0,
        lead_updated_at=lead.updated_at,
    )
    APIKey.objects.create(id="b" * 32, workspace=workspace, name="Key", secret_hash=b"y" * 32)

    workspace.delete()

    assert not APIKey.objects.filter(pk="b" * 32).exists()
    assert not DataSource.objects.filter(pk=source.pk).exists()
    assert not ImportBatch.objects.filter(pk=batch.pk).exists()
    assert not Company.objects.filter(pk=company.pk).exists()
    assert not Contact.objects.filter(pk=contact.pk).exists()
    assert not Lead.objects.filter(pk=lead.pk).exists()
    assert not CustomFieldDefinition.objects.filter(pk=definition.pk).exists()
    assert not CustomFieldValue.objects.filter(pk=custom_field_value.pk).exists()
    assert not ScoringConfiguration.objects.filter(pk=configuration.pk).exists()
    assert not ScoringRule.objects.filter(pk=rule.pk).exists()
    assert not LeadScore.objects.filter(pk=score.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_postgresql_composite_foreign_keys_reject_cross_workspace_writes() -> None:
    if connection.vendor != "postgresql":
        pytest.skip("PostgreSQL composite-FK verification requires an isolated PostgreSQL test DB.")

    workspace_one = Workspace.objects.create(name="First", slug="pg-first")
    workspace_two = Workspace.objects.create(name="Second", slug="pg-second")
    source_one = DataSource.objects.create(
        workspace=workspace_one,
        name="First source",
        provider="sample",
    )
    source_two = DataSource.objects.create(
        workspace=workspace_two,
        name="Second source",
        provider="sample",
    )
    same_workspace_source_two = DataSource.objects.create(
        workspace=workspace_one,
        name="Second source in first workspace",
        provider="sample",
    )
    batch_one = ImportBatch.objects.create(workspace=workspace_one, data_source=source_one)
    batch_two = ImportBatch.objects.create(workspace=workspace_two, data_source=source_two)
    same_workspace_batch_two = ImportBatch.objects.create(
        workspace=workspace_one,
        data_source=same_workspace_source_two,
    )
    company_one = Company.objects.create(
        workspace=workspace_one,
        name="First company",
        source_data_source=source_one,
        source_import_batch=batch_one,
    )
    company_two = Company.objects.create(
        workspace=workspace_two,
        name="Second company",
        source_data_source=source_two,
        source_import_batch=batch_two,
    )
    other_company_one = Company.objects.create(
        workspace=workspace_one,
        name="Other company",
    )
    contact_one = Contact.objects.create(workspace=workspace_one, company=company_one)
    contact_two = Contact.objects.create(workspace=workspace_two, company=company_two)
    lead_one = Lead.objects.create(
        workspace=workspace_one,
        company=company_one,
        contact=contact_one,
        data_source=source_one,
        import_batch=batch_one,
    )
    lead_two = Lead.objects.create(workspace=workspace_two, company=company_two)
    definition_one = CustomFieldDefinition.objects.create(
        workspace=workspace_one,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="segment",
        label="Segment",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    definition_two = CustomFieldDefinition.objects.create(
        workspace=workspace_two,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="segment",
        label="Segment",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )

    invalid_writes = [
        lambda: Contact.objects.create(workspace=workspace_one, company=company_two),
        lambda: Lead.objects.create(workspace=workspace_one, company=company_two),
        lambda: Lead.objects.create(workspace=workspace_one, contact=contact_two),
        lambda: Lead.objects.create(
            workspace=workspace_one,
            company=other_company_one,
            contact=contact_one,
        ),
        lambda: ImportBatch.objects.create(
            workspace=workspace_one,
            data_source=source_two,
        ),
        lambda: Company.objects.create(
            workspace=workspace_one,
            name="Foreign source",
            source_data_source=source_two,
        ),
        lambda: Company.objects.create(
            workspace=workspace_one,
            name="Mismatched batch",
            source_data_source=source_one,
            source_import_batch=same_workspace_batch_two,
        ),
        lambda: Contact.objects.create(
            workspace=workspace_one,
            company=company_one,
            source_data_source=source_one,
            source_import_batch=batch_two,
        ),
        lambda: Lead.objects.create(
            workspace=workspace_one,
            data_source=source_one,
            import_batch=same_workspace_batch_two,
        ),
        lambda: CustomFieldValue.objects.create(
            workspace=workspace_one,
            custom_field_definition=definition_two,
            company=company_one,
            value_text="invalid definition",
        ),
        lambda: CustomFieldValue.objects.create(
            workspace=workspace_one,
            custom_field_definition=definition_one,
            company=company_two,
            value_text="invalid company",
        ),
        lambda: CustomFieldValue.objects.create(
            workspace=workspace_one,
            custom_field_definition=definition_one,
            contact=contact_two,
            value_text="invalid contact",
        ),
        lambda: CustomFieldValue.objects.create(
            workspace=workspace_one,
            custom_field_definition=definition_one,
            lead=lead_two,
            value_text="invalid lead",
        ),
        lambda: LeadScore.objects.create(
            workspace=workspace_one,
            lead=lead_two,
            score=10,
            category=LeadScore.Category.LOW,
            explanation=[],
            rules_revision=0,
            lead_updated_at=lead_two.updated_at,
        ),
    ]
    for write in invalid_writes:
        _assert_integrity_error(write)

    assert lead_one.workspace_id == workspace_one.id

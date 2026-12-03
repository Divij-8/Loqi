import hashlib
import uuid
from datetime import UTC, datetime

import pytest
from django.db import IntegrityError, connection, transaction
from rest_framework.test import APIClient

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.custom_fields.models import CustomFieldDefinition, CustomFieldValue
from apps.ingestion.models import DataSource
from apps.leads.models import Lead
from apps.workspaces.models import APIKey, Workspace


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


def create_workspace(slug: str) -> tuple[Workspace, str]:
    workspace = Workspace.objects.create(name=slug.title(), slug=slug)
    key_id = uuid.uuid4().hex
    secret = f"secret-{slug}"
    APIKey.objects.create(
        id=key_id,
        workspace=workspace,
        name="Search test key",
        secret_hash=hashlib.sha256(secret.encode()).digest(),
    )
    return workspace, f"lq_live_{key_id}_{secret}"


def authenticate(client: APIClient, api_key: str) -> None:
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {api_key}")


def create_lead(
    workspace: Workspace,
    *,
    company_name: str = "Acme Analytics",
    domain: str = "acme.example",
    industry: str = "Software",
    country: str = "United States",
    state: str = "California",
    city: str = "San Francisco",
    company_size: str = "51-200",
    first_name: str = "Ada",
    last_name: str = "Lovelace",
    full_name: str | None = None,
    email: str = "ada@acme.example",
    job_title: str = "Chief Data Officer",
    department: str = "Analytics",
    lead_status: str = Lead.Status.NEW,
    data_source: DataSource | None = None,
    lead_id: uuid.UUID | None = None,
) -> Lead:
    company = Company.objects.create(
        workspace=workspace,
        name=company_name,
        domain=domain,
        industry=industry,
        country=country,
        state=state,
        city=city,
        company_size=company_size,
    )
    contact = Contact.objects.create(
        workspace=workspace,
        company=company,
        first_name=first_name,
        last_name=last_name,
        full_name=full_name,
        business_email=email,
        job_title=job_title,
        department=department,
    )
    kwargs = {
        "workspace": workspace,
        "company": company,
        "contact": contact,
        "data_source": data_source,
        "lead_status": lead_status,
    }
    if lead_id is not None:
        kwargs["id"] = lead_id
    return Lead.objects.create(**kwargs)


@pytest.fixture
def search_workspace() -> tuple[Workspace, str, DataSource, list[Lead]]:
    workspace, api_key = create_workspace("search-workspace")
    source = DataSource.objects.create(workspace=workspace, name="Test data", provider="test")
    leads = [
        create_lead(workspace, data_source=source),
        create_lead(
            workspace,
            company_name="Beta Health",
            domain="beta.example",
            industry="Healthcare",
            country="Canada",
            state="New York",
            city="New York",
            company_size="201-500",
            first_name="Lin",
            last_name="Chen",
            full_name="Lin Chen",
            email="lin@beta.example",
            job_title="VP Clinical Operations",
            department="Operations",
            lead_status=Lead.Status.CONVERTED,
            data_source=source,
        ),
    ]
    return workspace, api_key, source, leads


@pytest.mark.django_db
def test_empty_search_basic_response_and_authentication(api_client: APIClient) -> None:
    _, api_key = create_workspace("empty-search")
    missing_key = api_client.get("/api/v1/leads")
    assert missing_key.status_code == 401
    assert missing_key["WWW-Authenticate"] == "Bearer"

    authenticate(api_client, api_key)
    response = api_client.get("/api/v1/leads")
    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "pagination": {"page": 1, "page_size": 25, "total": 0, "total_pages": 0},
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("company_name", "aCmE aNa"),
        ("domain", " HTTPS://WWW.Acme.Example/path "),
        ("industry", "software"),
        ("country", "UNITED STATES"),
        ("state", "california"),
        ("city", "SAN FRANCISCO"),
        ("company_size", "51-200"),
    ],
)
def test_company_filters(api_client, search_workspace, parameter, value) -> None:
    _, api_key, _, _ = search_workspace
    authenticate(api_client, api_key)
    response = api_client.get("/api/v1/leads", {parameter: value})
    assert response.status_code == 200
    assert response.json()["pagination"]["total"] == 1
    assert response.json()["items"][0]["company"]["name"] == "Acme Analytics"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("parameter", "value"),
    [
        ("contact_name", "ada love"),
        ("email", " ADA@ACME.EXAMPLE "),
        ("job_title", "data officer"),
        ("department", "analytics"),
    ],
)
def test_contact_filters(api_client, search_workspace, parameter, value) -> None:
    _, api_key, _, _ = search_workspace
    authenticate(api_client, api_key)
    response = api_client.get("/api/v1/leads", {parameter: value})
    assert response.status_code == 200
    assert response.json()["pagination"]["total"] == 1
    assert response.json()["items"][0]["contact"]["first_name"] == "Ada"


@pytest.mark.django_db
def test_lead_filters_and_combined_and_semantics(api_client, search_workspace) -> None:
    _, api_key, source, leads = search_workspace
    Lead.objects.filter(pk=leads[0].pk).update(
        created_at=datetime(2025, 1, 15, tzinfo=UTC),
        updated_at=datetime(2025, 2, 15, tzinfo=UTC),
    )
    Lead.objects.filter(pk=leads[1].pk).update(
        created_at=datetime(2025, 3, 1, tzinfo=UTC),
        updated_at=datetime(2025, 4, 1, tzinfo=UTC),
    )
    authenticate(api_client, api_key)

    filters = [
        {"lead_status": "converted"},
        {"data_source_id": str(source.pk)},
        {"created_from": "2025-02-01T00:00:00Z"},
        {"created_to": "2025-02-01T00:00:00Z"},
        {"updated_from": "2025-03-01T00:00:00Z"},
        {"updated_to": "2025-03-01T00:00:00Z"},
        {"created_from": "2025-01-01T00:00:00Z", "created_to": "2025-02-01T00:00:00Z"},
        {"updated_from": "2025-02-01T00:00:00Z", "updated_to": "2025-03-01T00:00:00Z"},
        {"lead_status": "converted", "industry": "healthcare", "department": "operations"},
    ]
    totals = [
        api_client.get("/api/v1/leads", params).json()["pagination"]["total"] for params in filters
    ]
    assert totals == [1, 2, 1, 1, 1, 1, 1, 1, 1]


@pytest.mark.django_db
@pytest.mark.parametrize("entity", ["lead", "company", "contact"])
def test_custom_field_triple_matching_and_same_row_semantics(
    api_client, search_workspace, entity
) -> None:
    workspace, api_key, _, leads = search_workspace
    lead = leads[0]
    definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=entity,
        field_key="market_segment",
        label="Market segment",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    target = {
        "lead": {"lead": lead},
        "company": {"company": lead.company},
        "contact": {"contact": lead.contact},
    }[entity]
    CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=definition,
        value_text="Regulated healthcare",
        **target,
    )
    other_definition = CustomFieldDefinition.objects.create(
        workspace=workspace,
        entity_type=entity,
        field_key="other_field",
        label="Other field",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    CustomFieldValue.objects.create(
        workspace=workspace,
        custom_field_definition=other_definition,
        value_text="Regulated healthcare",
        **target,
    )

    authenticate(api_client, api_key)
    params = {
        "custom_field_entity": entity,
        "custom_field_key": "market_segment",
        "custom_field_value": "healthcare",
    }
    result = api_client.get("/api/v1/leads", params).json()
    assert result["pagination"]["total"] == 1
    assert result["items"][0]["id"] == str(lead.pk)

    CustomFieldValue.objects.filter(custom_field_definition=definition).update(value_text="Other")
    mismatch = api_client.get("/api/v1/leads", params).json()
    assert mismatch["pagination"]["total"] == 0


@pytest.mark.django_db
def test_custom_field_search_cannot_match_another_workspace(api_client, search_workspace) -> None:
    workspace, api_key, _, _ = search_workspace
    foreign_workspace, _ = create_workspace("custom-field-foreign")
    foreign_lead = create_lead(foreign_workspace, domain="foreign.example")
    definition = CustomFieldDefinition.objects.create(
        workspace=foreign_workspace,
        entity_type=CustomFieldDefinition.EntityType.COMPANY,
        field_key="private_segment",
        label="Private segment",
        field_type=CustomFieldDefinition.FieldType.TEXT,
    )
    CustomFieldValue.objects.create(
        workspace=foreign_workspace,
        custom_field_definition=definition,
        company=foreign_lead.company,
        value_text="secret-market",
    )

    authenticate(api_client, api_key)
    response = api_client.get(
        "/api/v1/leads",
        {
            "custom_field_entity": "company",
            "custom_field_key": "private_segment",
            "custom_field_value": "secret-market",
        },
    )
    assert response.status_code == 200
    assert response.json()["pagination"]["total"] == 0
    assert workspace.pk != foreign_workspace.pk


@pytest.mark.django_db
def test_pagination_limits_out_of_range_and_stable_tie_break(api_client) -> None:
    workspace, api_key = create_workspace("pagination")
    tie_ids = [uuid.UUID(int=2), uuid.UUID(int=1), uuid.UUID(int=3)]
    for lead_id in tie_ids:
        create_lead(
            workspace,
            company_name="Same Company",
            domain=f"{lead_id.hex}.example",
            email=f"{lead_id.hex}@example.test",
            lead_id=lead_id,
        )
    for index in range(27):
        create_lead(
            workspace,
            company_name=f"Company {index}",
            domain=f"company-{index}.example",
            email=f"person{index}@example.test",
        )

    authenticate(api_client, api_key)
    default_page = api_client.get("/api/v1/leads").json()
    assert len(default_page["items"]) == 25
    assert default_page["pagination"] == {
        "page": 1,
        "page_size": 25,
        "total": 30,
        "total_pages": 2,
    }
    second_page = api_client.get("/api/v1/leads", {"page": 2}).json()
    assert len(second_page["items"]) == 5
    assert api_client.get("/api/v1/leads", {"page": 8}).json()["items"] == []
    largest_page = api_client.get("/api/v1/leads", {"page_size": 100})
    assert largest_page.status_code == 200
    assert len(largest_page.json()["items"]) == 30

    ties = api_client.get(
        "/api/v1/leads",
        {"company_name": "same company", "sort_by": "company_name", "sort_order": "asc"},
    ).json()["items"]
    assert [item["id"] for item in ties] == [str(item) for item in sorted(tie_ids)]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "sort_by",
    [
        "created_at",
        "updated_at",
        "lead_status",
        "company_name",
        "company_domain",
        "industry",
        "company_size",
        "contact_name",
    ],
)
def test_sort_allowlist_and_directions(api_client, search_workspace, sort_by) -> None:
    _, api_key, _, _ = search_workspace
    authenticate(api_client, api_key)
    ascending = api_client.get("/api/v1/leads", {"sort_by": sort_by, "sort_order": "asc"})
    descending = api_client.get("/api/v1/leads", {"sort_by": sort_by, "sort_order": "desc"})
    assert ascending.status_code == descending.status_code == 200
    assert [item["id"] for item in ascending.json()["items"]] == list(
        reversed([item["id"] for item in descending.json()["items"]])
    )


@pytest.mark.django_db
def test_validation_error_responses_and_parameter_rejection(api_client, search_workspace) -> None:
    _, api_key, _, _ = search_workspace
    authenticate(api_client, api_key)

    assert api_client.get("/api/v1/leads", {"workspace_id": "ignored"}).json() == {
        "detail": {
            "message": "Unsupported search parameter(s)",
            "parameters": ["workspace_id"],
        }
    }
    assert api_client.get("/api/v1/leads", {"sort_by": "company_address"}).status_code == 422
    assert api_client.get("/api/v1/leads", {"page": "0"}).json() == {
        "detail": [
            {
                "type": "greater_than_equal",
                "loc": ["query", "page"],
                "msg": "Input should be greater than or equal to 1",
                "input": "0",
                "ctx": {"ge": 1},
            }
        ]
    }
    assert api_client.get("/api/v1/leads", {"page_size": "101"}).status_code == 422
    assert api_client.get("/api/v1/leads", {"domain": "not a domain"}).status_code == 422
    assert api_client.get("/api/v1/leads", {"email": "not-an-email"}).status_code == 422
    assert api_client.get("/api/v1/leads", {"created_from": "2025-01-01T00:00:00"}).json() == {
        "detail": "created_from must include a timezone offset"
    }
    assert api_client.get("/api/v1/leads", {"company_name": " "}).json() == {
        "detail": "company_name must not be empty"
    }
    assert api_client.get("/api/v1/leads", {"custom_field_key": "segment"}).json() == {
        "detail": (
            "custom_field_entity, custom_field_key, and custom_field_value "
            "must be supplied together"
        )
    }
    assert (
        api_client.get(
            "/api/v1/leads",
            {"created_from": "2025-02-01T00:00:00Z", "created_to": "2025-01-01T00:00:00Z"},
        ).status_code
        == 422
    )
    assert api_client.get("/api/v1/leads?page=1&page=2").json() == {
        "detail": {
            "message": "Search parameters may only be supplied once",
            "parameters": ["page"],
        }
    }


@pytest.mark.django_db
def test_workspace_isolation_and_foreign_data_source(api_client, search_workspace) -> None:
    first_workspace, first_key, source, _ = search_workspace
    other_workspace, other_key = create_workspace("other-search-workspace")
    foreign_source = DataSource.objects.create(
        workspace=other_workspace, name="Foreign data", provider="test"
    )
    create_lead(
        other_workspace,
        company_name="Private Systems",
        domain="private.example",
        email="private@private.example",
        data_source=foreign_source,
    )
    foreign_lead = create_lead(
        first_workspace,
        company_name="Bad cross tenant reference",
        domain="cross.example",
        email="cross@cross.example",
    )
    foreign_company = Company.objects.create(
        workspace=other_workspace,
        name="Foreign linked company",
        domain="foreign-linked.example",
    )
    if connection.vendor == "postgresql":
        with pytest.raises(IntegrityError), transaction.atomic():
            Lead.objects.filter(pk=foreign_lead.pk).update(company_id=foreign_company.pk)
    else:
        Lead.objects.filter(pk=foreign_lead.pk).update(company_id=foreign_company.pk)

    authenticate(api_client, other_key)
    assert api_client.get("/api/v1/leads").json()["pagination"]["total"] == 1
    assert (
        api_client.get("/api/v1/leads", {"data_source_id": str(foreign_source.pk)}).json()[
            "pagination"
        ]["total"]
        == 1
    )
    assert (
        api_client.get("/api/v1/leads", {"company_name": "Acme"}).json()["pagination"]["total"] == 0
    )

    authenticate(api_client, first_key)
    assert (
        api_client.get("/api/v1/leads", {"data_source_id": str(source.pk)}).json()["pagination"][
            "total"
        ]
        == 2
    )
    assert (
        api_client.get("/api/v1/leads", {"data_source_id": str(uuid.uuid4())}).json()["pagination"][
            "total"
        ]
        == 0
    )
    assert (
        api_client.get("/api/v1/leads", {"data_source_id": str(foreign_source.pk)}).json()[
            "pagination"
        ]["total"]
        == 0
    )
    assert (
        api_client.get("/api/v1/leads", {"company_name": "Foreign linked"}).json()["pagination"][
            "total"
        ]
        == 0
    )


@pytest.mark.django_db
def test_invalid_api_key_is_rejected(api_client, search_workspace) -> None:
    _, _, _, _ = search_workspace
    response = api_client.get("/api/v1/leads", HTTP_AUTHORIZATION="Bearer lq_live_invalid_secret")
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Bearer"

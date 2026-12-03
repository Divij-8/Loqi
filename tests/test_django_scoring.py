import hashlib
import uuid
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.leads.models import Lead
from apps.scoring.models import LeadScore, ScoringConfiguration, ScoringRule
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
        name="Scoring test key",
        secret_hash=hashlib.sha256(secret.encode()).digest(),
    )
    return workspace, f"lq_live_{key_id}_{secret}"


def authenticate(client: APIClient, api_key: str) -> None:
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {api_key}")


def create_lead(
    workspace: Workspace,
    *,
    suffix: str = "1",
    company_name: str = "Acme Systems",
    domain: str = "acme.example",
    industry: str = "Software",
    employee_count: int = 80,
    company_size: str = "51-200",
    country: str = "United States",
    state: str = "California",
    city: str = "San Francisco",
    first_name: str | None = "Ada",
    last_name: str | None = "Lovelace",
    full_name: str | None = None,
    email: str | None = "ada@acme.example",
    job_title: str | None = "Engineering Manager",
    department: str | None = "Engineering",
    seniority: str | None = None,
    phone_number: str | None = None,
    status: str = Lead.Status.NEW,
    verification_status: str = Lead.VerificationStatus.UNVERIFIED,
) -> Lead:
    company = Company.objects.create(
        workspace=workspace,
        name=company_name,
        domain=domain,
        industry=industry,
        employee_count=employee_count,
        company_size=company_size,
        country=country,
        state=state,
        city=city,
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
        seniority=seniority,
        phone_number=phone_number,
    )
    return Lead.objects.create(
        workspace=workspace,
        company=company,
        contact=contact,
        lead_status=status,
        verification_status=verification_status,
    )


@pytest.fixture
def scoring_workspace() -> tuple[Workspace, str, Lead]:
    workspace, api_key = create_workspace("scoring-workspace")
    lead = create_lead(workspace)
    return workspace, api_key, lead


def create_rule(
    client: APIClient,
    *,
    name: str = "Industry match",
    field: str = "company.industry",
    operator: str = "equals",
    value="Software",
    points: int = 20,
    priority: int = 100,
    is_active: bool = True,
    description: str | None = None,
    api_key: str,
):
    return client.post(
        "/api/v1/scoring/rules",
        {
            "name": name,
            "description": description,
            "field": field,
            "operator": operator,
            "value": value,
            "points": points,
            "priority": priority,
            "is_active": is_active,
        },
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {api_key}",
    )


@pytest.mark.django_db
def test_default_configuration_is_returned_without_creating_a_row(
    api_client, scoring_workspace
) -> None:
    workspace, api_key, _lead = scoring_workspace
    authenticate(api_client, api_key)

    response = api_client.get("/api/v1/scoring/configuration")

    assert response.status_code == 200
    assert response.json() == {"medium_threshold": 40, "high_threshold": 70}
    assert not ScoringConfiguration.objects.filter(workspace=workspace).exists()


@pytest.mark.django_db
def test_configuration_updates_validate_thresholds_and_stale_scores(
    api_client, scoring_workspace
) -> None:
    workspace, api_key, lead = scoring_workspace
    authenticate(api_client, api_key)
    create_rule(api_client, api_key=api_key, points=40)

    scored = api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json")
    assert scored.status_code == 200
    assert scored.json()["category"] == "medium"

    updated = api_client.put(
        "/api/v1/scoring/configuration",
        {"medium_threshold": 50, "high_threshold": 80},
        format="json",
    )
    latest = api_client.get(f"/api/v1/leads/{lead.pk}/score")
    invalid = api_client.put(
        "/api/v1/scoring/configuration",
        {"medium_threshold": 80, "high_threshold": 70},
        format="json",
    )

    assert updated.status_code == 200
    assert updated.json() == {"medium_threshold": 50, "high_threshold": 80}
    assert latest.json()["stale"] is True
    assert invalid.status_code == 422
    assert ScoringConfiguration.objects.get(workspace=workspace).rules_revision == 2


@pytest.mark.django_db
def test_rule_create_list_update_activation_and_delete(api_client, scoring_workspace) -> None:
    _workspace, api_key, _lead = scoring_workspace
    authenticate(api_client, api_key)

    created = create_rule(
        api_client,
        api_key=api_key,
        name="  Software   priority ",
        description="  Prefer   software companies ",
        points=30,
        priority=5,
    )
    rule = created.json()
    assert created.status_code == 201
    assert rule["name"] == "Software priority"
    assert rule["description"] == "Prefer software companies"
    assert rule["field"] == "company.industry"
    assert rule["value"] == "Software"
    assert set(rule) == {
        "id",
        "name",
        "description",
        "field",
        "operator",
        "value",
        "points",
        "priority",
        "is_active",
        "created_at",
        "updated_at",
    }

    listed = api_client.get("/api/v1/scoring/rules")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [rule["id"]]

    updated = api_client.patch(
        f"/api/v1/scoring/rules/{rule['id']}",
        {"points": 35, "description": None},
        format="json",
    )
    deactivated = api_client.post(f"/api/v1/scoring/rules/{rule['id']}/deactivate")
    activated = api_client.post(f"/api/v1/scoring/rules/{rule['id']}/activate")
    deleted = api_client.delete(f"/api/v1/scoring/rules/{rule['id']}")

    assert updated.status_code == 200
    assert updated.json()["points"] == 35
    assert updated.json()["description"] is None
    assert deactivated.json()["is_active"] is False
    assert activated.json()["is_active"] is True
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert api_client.get("/api/v1/scoring/rules").json() == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "operator", "value", "expected"),
    [
        ("company.name", "equals", "ACME SYSTEMS", True),
        ("company.domain", "equals", "HTTPS://WWW.Acme.Example/path", True),
        ("company.industry", "contains", "soft", True),
        ("company.sub_industry", "is_empty", None, True),
        ("company.employee_count", "greater_than", 50, True),
        ("company.employee_count", "less_than", 100, True),
        ("company.company_size", "in", ["1-10", "51-200"], True),
        ("company.country", "not_in", ["Canada"], True),
        ("company.state", "equals", "california", True),
        ("company.city", "not_equals", "Toronto", True),
        ("contact.first_name", "equals", "ADA", True),
        ("contact.last_name", "contains", "lace", True),
        ("contact.full_name", "is_empty", None, True),
        ("contact.job_title", "not_contains", "director", True),
        ("contact.department", "in", ["Engineering"], True),
        ("contact.seniority", "is_empty", None, True),
        ("contact.business_email", "equals", "ADA@ACME.EXAMPLE", True),
        ("contact.phone_number", "is_empty", None, True),
        ("lead.status", "equals", "NEW", True),
        ("lead.verification_status", "not_equals", "verified", True),
        ("company.industry", "equals", "healthcare", False),
    ],
)
def test_typed_rule_operators_and_explanations(
    api_client, scoring_workspace, field, operator, value, expected
) -> None:
    _workspace, api_key, lead = scoring_workspace
    authenticate(api_client, api_key)
    created = create_rule(
        api_client,
        api_key=api_key,
        name=f"Rule {field} {operator}",
        field=field,
        operator=operator,
        value=value,
        points=4,
        priority=1,
    )
    assert created.status_code == 201, created.content

    result = api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json")

    assert result.status_code == 200
    explanation = result.json()["explanation"][0]
    assert explanation["matched"] is expected
    assert explanation["points_awarded"] == (4 if expected else 0)
    assert explanation["rule_id"] == created.json()["id"]
    assert explanation["field"] == field


@pytest.mark.django_db
def test_multiple_rules_deterministic_score_and_persisted_snapshot(
    api_client, scoring_workspace
) -> None:
    workspace, api_key, lead = scoring_workspace
    authenticate(api_client, api_key)
    rules = [
        ("industry", "company.industry", "equals", "software", 30, 1),
        ("name", "company.name", "contains", "acme", 20, 2),
        ("employees", "company.employee_count", "greater_than", 50, 25, 3),
        ("non-match", "company.country", "equals", "Canada", 20, 4),
    ]
    for name, field, operator, value, points, priority in rules:
        response = create_rule(
            api_client,
            api_key=api_key,
            name=name,
            field=field,
            operator=operator,
            value=value,
            points=points,
            priority=priority,
        )
        assert response.status_code == 201

    scored = api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json")
    stored = LeadScore.objects.get(workspace=workspace, lead=lead)
    latest = api_client.get(f"/api/v1/leads/{lead.pk}/score")

    assert scored.status_code == 200
    assert scored.json()["score"] == 75
    assert scored.json()["category"] == "high"
    assert scored.json()["qualification_status"] == "qualified"
    assert scored.json()["stale"] is False
    assert [item["name"] for item in scored.json()["explanation"]] == [
        "industry",
        "name",
        "employees",
        "non-match",
    ]
    assert scored.json()["explanation"][-1]["points_awarded"] == 0
    assert stored.score == 75
    assert stored.category == LeadScore.Category.HIGH
    assert len(stored.explanation) == 4
    assert latest.json() == scored.json()
    lead.refresh_from_db()
    assert lead.qualification_score == Decimal("75.00")
    assert lead.qualification_status == Lead.QualificationStatus.QUALIFIED


@pytest.mark.django_db
def test_no_matching_rules_and_missing_associations_score_as_empty(api_client) -> None:
    workspace, api_key = create_workspace("empty-scoring")
    lead = Lead.objects.create(workspace=workspace)
    authenticate(api_client, api_key)
    create_rule(
        api_client,
        api_key=api_key,
        name="Missing company",
        field="company.industry",
        operator="is_empty",
        value=None,
        points=20,
    )
    create_rule(
        api_client,
        api_key=api_key,
        name="Missing email",
        field="contact.business_email",
        operator="is_empty",
        value=None,
        points=30,
    )

    result = api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json")

    assert result.status_code == 200
    assert result.json()["score"] == 50
    assert result.json()["category"] == "medium"
    assert all(item["matched"] for item in result.json()["explanation"])
    assert LeadScore.objects.filter(workspace=workspace, lead=lead).count() == 1


@pytest.mark.django_db
def test_rule_changes_and_record_changes_mark_score_stale(api_client, scoring_workspace) -> None:
    _workspace, api_key, lead = scoring_workspace
    authenticate(api_client, api_key)
    created = create_rule(api_client, api_key=api_key, points=30)
    rule_id = created.json()["id"]
    assert (
        api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json").json()["stale"]
        is False
    )

    updated_rule = api_client.patch(
        f"/api/v1/scoring/rules/{rule_id}",
        {"points": 40},
        format="json",
    )
    assert updated_rule.status_code == 200
    assert api_client.get(f"/api/v1/leads/{lead.pk}/score").json()["stale"] is True

    rescored = api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json")
    assert rescored.json()["score"] == 40
    assert rescored.json()["stale"] is False
    assert api_client.get(f"/api/v1/leads/{lead.pk}/score").json()["stale"] is False

    lead.company.industry = "Healthcare"
    lead.company.save()
    assert api_client.get(f"/api/v1/leads/{lead.pk}/score").json()["stale"] is True
    assert api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json").json()["score"] == 0

    lead.contact.job_title = "Product Manager"
    lead.contact.save()
    assert api_client.get(f"/api/v1/leads/{lead.pk}/score").json()["stale"] is True
    refreshed = api_client.post(f"/api/v1/leads/{lead.pk}/score", {}, format="json")
    assert refreshed.json()["stale"] is False

    lead.refresh_from_db()
    lead.lead_status = Lead.Status.CONVERTED
    lead.save()
    assert api_client.get(f"/api/v1/leads/{lead.pk}/score").json()["stale"] is True


@pytest.mark.django_db
def test_rule_validation_limits_and_exact_error_contracts(api_client, scoring_workspace) -> None:
    _workspace, api_key, _lead = scoring_workspace
    authenticate(api_client, api_key)

    unsupported_field = create_rule(api_client, api_key=api_key, field="company.address")
    unsupported_operator = create_rule(
        api_client,
        api_key=api_key,
        field="company.name",
        operator="greater_than",
        value=10,
    )
    invalid_enum_value = create_rule(
        api_client,
        api_key=api_key,
        field="lead.status",
        value="unknown",
    )
    invalid_number = create_rule(
        api_client,
        api_key=api_key,
        field="company.employee_count",
        value=True,
    )
    first = create_rule(api_client, api_key=api_key, name="First", points=60)
    second = create_rule(api_client, api_key=api_key, name="Second", points=40)
    too_many_points = create_rule(api_client, api_key=api_key, name="Third", points=1)
    unknown_field = api_client.post(
        "/api/v1/scoring/rules",
        {
            "name": "Unknown API field",
            "field": "company.address",
            "operator": "equals",
            "value": "Main Street",
            "points": 1,
        },
        format="json",
    )
    extra_field = api_client.post(
        "/api/v1/scoring/rules",
        {
            "name": "Forged workspace",
            "field": "company.name",
            "operator": "equals",
            "value": "Acme",
            "points": 1,
            "workspace_id": str(_workspace.pk),
        },
        format="json",
    )
    empty_patch = api_client.patch(
        f"/api/v1/scoring/rules/{first.json()['id']}",
        {},
        format="json",
    )

    assert unsupported_field.status_code == 422
    assert unsupported_operator.status_code == 422
    assert invalid_enum_value.status_code == 422
    assert invalid_number.status_code == 422
    assert first.status_code == second.status_code == 201
    assert too_many_points.status_code == 422
    assert unknown_field.status_code == 422
    assert extra_field.status_code == 422
    assert empty_patch.status_code == 422
    assert extra_field.json()["detail"][0]["type"] == "extra_forbidden"


@pytest.mark.django_db
def test_rule_limit_and_duplicate_name_conflict(api_client, scoring_workspace) -> None:
    workspace, api_key, _lead = scoring_workspace
    authenticate(api_client, api_key)
    ScoringRule.objects.bulk_create(
        [
            ScoringRule(
                workspace=workspace,
                name=f"Existing {index}",
                field_key="company.name",
                operator="equals",
                comparison_value="Acme",
                points=0,
                is_active=False,
            )
            for index in range(100)
        ]
    )

    over_limit = create_rule(api_client, api_key=api_key, name="One hundred one")
    assert over_limit.status_code == 409

    ScoringRule.objects.filter(workspace=workspace).delete()
    first = create_rule(api_client, api_key=api_key, name="Repeated")
    conflict = create_rule(api_client, api_key=api_key, name="Repeated")
    assert first.status_code == 201
    assert conflict.status_code == 409


@pytest.mark.django_db
def test_batch_rescoring_is_bounded_and_stale_only_by_default(api_client) -> None:
    workspace, api_key = create_workspace("batch-rescore")
    leads = [
        create_lead(
            workspace,
            suffix=str(index),
            domain=f"company-{index}.example",
            email=f"person{index}@company-{index}.example",
            company_name=f"Company {index}",
        )
        for index in range(3)
    ]
    authenticate(api_client, api_key)
    create_rule(api_client, api_key=api_key, points=10)

    first = api_client.post(
        "/api/v1/scoring/rescore-batch",
        {"limit": 2},
        format="json",
    )
    second = api_client.post(
        "/api/v1/scoring/rescore-batch",
        {"limit": 2},
        format="json",
    )
    exhausted = api_client.post(
        "/api/v1/scoring/rescore-batch",
        {"limit": 2},
        format="json",
    )
    all_records = api_client.post(
        "/api/v1/scoring/rescore-batch",
        {"limit": 50, "stale_only": False},
        format="json",
    )
    invalid_limit = api_client.post(
        "/api/v1/scoring/rescore-batch",
        {"limit": 51},
        format="json",
    )

    assert first.status_code == 200
    assert first.json()["processed_count"] == 2
    assert first.json()["limit"] == 2
    assert first.json()["stale_only"] is True
    assert second.json()["processed_count"] == 1
    assert exhausted.json()["processed_count"] == 0
    assert all_records.json()["processed_count"] == 3
    assert invalid_limit.status_code == 422
    assert LeadScore.objects.filter(workspace=workspace).count() == 3
    assert {item["lead_id"] for item in first.json()["results"]}.isdisjoint(
        item["lead_id"] for item in second.json()["results"]
    )
    assert {
        item["lead_id"] for item in first.json()["results"] + second.json()["results"]
    } == {
        str(lead.pk) for lead in leads
    }


@pytest.mark.django_db
def test_workspace_isolation_for_rules_and_score_reads_and_writes(api_client) -> None:
    first_workspace, first_key = create_workspace("scoring-tenant-one")
    second_workspace, second_key = create_workspace("scoring-tenant-two")
    first_lead = create_lead(first_workspace)
    second_lead = create_lead(
        second_workspace,
        company_name="Private Co",
        domain="private.example",
        email="private@private.example",
    )
    authenticate(api_client, first_key)
    foreign_rule = create_rule(api_client, api_key=first_key)
    foreign_score = api_client.post(
        f"/api/v1/leads/{second_lead.pk}/score",
        {},
        format="json",
    )
    assert foreign_score.status_code == 404
    own_score = api_client.post(f"/api/v1/leads/{first_lead.pk}/score", {}, format="json")
    rule_id = foreign_rule.json()["id"]

    authenticate(api_client, second_key)
    assert api_client.get("/api/v1/scoring/rules").json() == []
    assert api_client.get(f"/api/v1/leads/{first_lead.pk}/score").status_code == 404
    assert (
        api_client.patch(
            f"/api/v1/scoring/rules/{rule_id}",
            {"points": 10},
            format="json",
        ).status_code
        == 404
    )
    assert api_client.delete(f"/api/v1/scoring/rules/{rule_id}").status_code == 404
    own_second_score = api_client.post(
        f"/api/v1/leads/{second_lead.pk}/score",
        {},
        format="json",
    )

    assert own_score.status_code == 200
    assert own_second_score.status_code == 200
    assert ScoringRule.objects.filter(workspace=first_workspace).count() == 1
    assert ScoringRule.objects.filter(workspace=second_workspace).count() == 0
    assert LeadScore.objects.filter(workspace=first_workspace).count() == 1
    assert LeadScore.objects.filter(workspace=second_workspace).count() == 1
    assert not LeadScore.objects.filter(workspace=second_workspace, lead=first_lead).exists()


@pytest.mark.django_db
def test_missing_invalid_authentication_and_missing_score_behavior(
    api_client, scoring_workspace
) -> None:
    _workspace, api_key, lead = scoring_workspace
    missing = api_client.get("/api/v1/scoring/rules")
    assert missing.status_code == 401
    assert missing["WWW-Authenticate"] == "Bearer"

    invalid = api_client.get(
        "/api/v1/scoring/configuration",
        HTTP_AUTHORIZATION="Bearer lq_live_invalid_secret",
    )
    assert invalid.status_code == 401
    assert invalid["WWW-Authenticate"] == "Bearer"

    authenticate(api_client, api_key)
    no_score = api_client.get(f"/api/v1/leads/{lead.pk}/score")
    missing_lead = api_client.post(f"/api/v1/leads/{uuid.uuid4()}/score", {}, format="json")
    assert no_score.status_code == 404
    assert no_score.json() == {"detail": "Latest score not found for this lead"}
    assert missing_lead.status_code == 404
    assert missing_lead.json() == {"detail": "Workspace or lead not found"}


@pytest.mark.django_db
def test_body_and_uuid_validation_uses_api_error_envelope(
    api_client, scoring_workspace
) -> None:
    _workspace, api_key, _lead = scoring_workspace
    authenticate(api_client, api_key)
    missing_body = api_client.post("/api/v1/scoring/rescore-batch")
    invalid_uuid = api_client.post("/api/v1/leads/not-a-uuid/score", {}, format="json")
    invalid_points = api_client.post(
        "/api/v1/scoring/rules",
        {
            "name": "Bad points",
            "field": "company.name",
            "operator": "equals",
            "value": "Acme",
            "points": True,
        },
        format="json",
    )

    assert missing_body.status_code == 422
    assert missing_body.json() == {
        "detail": [
            {
                "type": "missing",
                "loc": ["body"],
                "msg": "Field required",
                "input": None,
            }
        ]
    }
    assert invalid_uuid.status_code == 422
    assert invalid_uuid.json()["detail"][0]["loc"] == ["path", "lead_id"]
    assert invalid_points.status_code == 422

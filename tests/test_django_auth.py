import hashlib
import re

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.workspaces.models import APIKey, Workspace

PROVISIONING_TOKEN = "test-django-provisioning-token"
API_KEY_PATTERN = re.compile(r"^lq_live_[0-9a-f]{32}_[A-Za-z0-9_-]+$")


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def provisioning_token(settings) -> str:
    settings.LOQI_PROVISIONING_TOKEN = PROVISIONING_TOKEN
    return PROVISIONING_TOKEN


def provision_workspace(
    client: APIClient,
    token: str,
    name: str,
    slug: str,
    **extra_fields,
):
    return client.post(
        "/api/v1/workspaces",
        {
            "name": name,
            "slug": slug,
            **extra_fields,
        },
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {token}",
    )


def create_workspace(client: APIClient, token: str, name: str, slug: str):
    response = provision_workspace(client, token, name, slug)
    assert response.status_code == 201
    body = response.json()
    return body["workspace"], body["api_key_id"], body["api_key"]


def auth_header(api_key: str) -> dict[str, str]:
    return {"HTTP_AUTHORIZATION": f"Bearer {api_key}"}


def assert_auth_failure(response) -> None:
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def assert_secret_hashed(key_id: str, raw_key: str) -> None:
    api_key = APIKey.objects.get(pk=key_id)
    secret = raw_key.split("_", 3)[3]
    assert API_KEY_PATTERN.fullmatch(raw_key)
    assert api_key.secret_hash == hashlib.sha256(secret.encode("utf-8")).digest()
    assert raw_key.encode("utf-8") not in api_key.secret_hash


@pytest.mark.django_db
def test_workspace_provisioning_returns_secret_once_and_stores_only_digest(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    response = provision_workspace(api_client, provisioning_token, "DIIGOO", "diigoo")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"workspace", "api_key_id", "api_key"}
    assert set(body["workspace"]) == {"id", "name", "slug", "created_at"}
    assert body["workspace"]["name"] == "DIIGOO"
    assert body["workspace"]["slug"] == "diigoo"
    assert_secret_hashed(body["api_key_id"], body["api_key"])

    listed = api_client.get(
        "/api/v1/workspaces/me/api-keys",
        **auth_header(body["api_key"]),
    )
    assert listed.status_code == 200
    assert "api_key" not in listed.json()[0]
    assert "secret_hash" not in listed.json()[0]


@pytest.mark.django_db
def test_provisioning_requires_configured_valid_bearer_token(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    payload = {"name": "Nope", "slug": "nope"}

    missing = api_client.post("/api/v1/workspaces", payload, format="json")
    invalid = api_client.post(
        "/api/v1/workspaces",
        payload,
        format="json",
        HTTP_AUTHORIZATION="Bearer wrong-token",
    )
    assert_auth_failure(missing)
    assert_auth_failure(invalid)
    assert missing.json() == {"detail": "Valid provisioning credentials are required"}
    assert invalid.json() == {"detail": "Valid provisioning credentials are required"}
    assert Workspace.objects.count() == 0


@pytest.mark.django_db
def test_unconfigured_provisioning_returns_service_unavailable(
    api_client: APIClient,
    settings,
) -> None:
    settings.LOQI_PROVISIONING_TOKEN = None

    response = api_client.post(
        "/api/v1/workspaces",
        {"name": "Nope", "slug": "nope"},
        format="json",
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Workspace provisioning is not configured"}


@pytest.mark.django_db
def test_workspace_authentication_derives_identity_from_key_only(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    workspace, _, api_key = create_workspace(api_client, provisioning_token, "First", "first")
    other_workspace, _, _ = create_workspace(api_client, provisioning_token, "Second", "second")

    response = api_client.get(
        f"/api/v1/workspaces/me?workspace_id={other_workspace['id']}",
        **auth_header(api_key),
    )

    assert response.status_code == 200
    assert response.json()["id"] == workspace["id"]
    assert set(response.json()) == {"id", "name", "slug", "created_at"}


@pytest.mark.django_db
def test_missing_malformed_invalid_revoked_and_provisioning_tokens_are_rejected(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    workspace, key_id, api_key = create_workspace(
        api_client, provisioning_token, "Example", "example"
    )

    responses = [
        api_client.get("/api/v1/workspaces/me"),
        api_client.get("/api/v1/workspaces/me", HTTP_AUTHORIZATION="Basic invalid"),
        api_client.get(
            "/api/v1/workspaces/me",
            HTTP_AUTHORIZATION="Bearer malformed",
        ),
        api_client.get(
            "/api/v1/workspaces/me",
            HTTP_AUTHORIZATION=f"Bearer lq_live_{'0' * 32}_wrong",
        ),
        api_client.get(
            "/api/v1/workspaces/me",
            HTTP_AUTHORIZATION=f"Bearer {provisioning_token}",
        ),
    ]
    for response in responses:
        assert_auth_failure(response)
        assert response.json() == {"detail": "A valid API key is required"}

    APIKey.objects.filter(pk=key_id).update(revoked_at=timezone.now())
    revoked = api_client.get(
        "/api/v1/workspaces/me",
        **auth_header(api_key),
    )
    assert_auth_failure(revoked)
    assert revoked.json() == {"detail": "A valid API key is required"}
    assert workspace["id"] == str(Workspace.objects.get(slug="example").pk)


@pytest.mark.django_db
def test_authentication_credentials_are_not_exposed_in_errors_or_logs(
    api_client: APIClient,
    provisioning_token: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    api_key_secret = "invalid-api-key-secret"
    provisioning_secret = "invalid-provisioning-secret"

    invalid_key = api_client.get(
        "/api/v1/workspaces/me",
        **auth_header(api_key_secret),
    )
    invalid_provisioning = api_client.post(
        "/api/v1/workspaces",
        {"name": "Example", "slug": "example"},
        format="json",
        **auth_header(provisioning_secret),
    )

    assert invalid_key.status_code == 401
    assert invalid_provisioning.status_code == 401
    assert api_key_secret not in invalid_key.content.decode()
    assert provisioning_secret not in invalid_provisioning.content.decode()
    assert api_key_secret not in caplog.text
    assert provisioning_secret not in caplog.text


@pytest.mark.django_db
def test_api_key_creation_and_listing_are_workspace_scoped(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    first_workspace, _, first_key = create_workspace(
        api_client, provisioning_token, "First", "first"
    )
    second_workspace, second_key_id, second_key = create_workspace(
        api_client, provisioning_token, "Second", "second"
    )

    created = api_client.post(
        "/api/v1/workspaces/me/api-keys",
        {"name": "Integration", "workspace_id": first_workspace["id"]},
        format="json",
        **auth_header(second_key),
    )
    assert created.status_code == 201
    body = created.json()
    assert set(body) == {"id", "name", "created_at", "revoked_at", "api_key"}
    assert body["name"] == "Integration"
    assert_secret_hashed(body["id"], body["api_key"])
    assert str(APIKey.objects.get(pk=body["id"]).workspace_id) == second_workspace["id"]

    listed = api_client.get(
        "/api/v1/workspaces/me/api-keys",
        **auth_header(second_key),
    )
    assert listed.status_code == 200
    expected_ids = list(
        APIKey.objects.filter(workspace_id=second_workspace["id"])
        .order_by("created_at", "id")
        .values_list("id", flat=True)
    )
    assert [key["id"] for key in listed.json()] == expected_ids
    assert second_key_id in expected_ids
    assert all("api_key" not in key and "secret_hash" not in key for key in listed.json())
    assert (
        str(APIKey.objects.get(pk=first_key.split("_", 3)[2]).workspace_id) == first_workspace["id"]
    )


@pytest.mark.django_db
def test_rotation_revokes_old_key_and_returns_a_working_one_time_secret(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    _, old_key_id, old_key = create_workspace(api_client, provisioning_token, "Example", "example")

    rotated = api_client.post(
        f"/api/v1/workspaces/me/api-keys/{old_key_id}/rotate",
        {"name": "Rotated"},
        format="json",
        **auth_header(old_key),
    )

    assert rotated.status_code == 200
    replacement = rotated.json()
    assert set(replacement) == {"id", "name", "created_at", "revoked_at", "api_key"}
    assert replacement["name"] == "Rotated"
    assert replacement["api_key"] != old_key
    assert_secret_hashed(replacement["id"], replacement["api_key"])
    assert APIKey.objects.get(pk=old_key_id).revoked_at is not None
    assert_auth_failure(api_client.get("/api/v1/workspaces/me", **auth_header(old_key)))
    assert (
        api_client.get(
            "/api/v1/workspaces/me",
            **auth_header(replacement["api_key"]),
        ).status_code
        == 200
    )

    repeated = api_client.post(
        f"/api/v1/workspaces/me/api-keys/{old_key_id}/rotate",
        {"name": "Second attempt"},
        format="json",
        **auth_header(replacement["api_key"]),
    )
    assert repeated.status_code == 409
    assert repeated.json() == {"detail": "API key is already revoked"}


@pytest.mark.django_db
def test_revocation_is_empty_204_and_idempotent(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    _, key_id, api_key = create_workspace(api_client, provisioning_token, "Example", "example")
    sibling = api_client.post(
        "/api/v1/workspaces/me/api-keys",
        {"name": "Revoker"},
        format="json",
        **auth_header(api_key),
    )
    assert sibling.status_code == 201
    revoker_key = sibling.json()["api_key"]

    response = api_client.delete(
        f"/api/v1/workspaces/me/api-keys/{key_id}",
        **auth_header(revoker_key),
    )
    repeated = api_client.delete(
        f"/api/v1/workspaces/me/api-keys/{key_id}",
        **auth_header(revoker_key),
    )

    assert response.status_code == 204
    assert response.content == b""
    assert repeated.status_code == 204
    assert repeated.content == b""
    assert APIKey.objects.get(pk=key_id).revoked_at is not None


@pytest.mark.django_db
def test_cross_workspace_key_operations_are_not_found_and_leave_owner_key_active(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    first_workspace, first_key_id, first_key = create_workspace(
        api_client, provisioning_token, "First", "first"
    )
    second_workspace, _, second_key = create_workspace(
        api_client, provisioning_token, "Second", "second"
    )

    hidden = api_client.delete(
        f"/api/v1/workspaces/me/api-keys/{first_key_id}",
        **auth_header(second_key),
    )
    rotate = api_client.post(
        f"/api/v1/workspaces/me/api-keys/{first_key_id}/rotate",
        {"name": "Unauthorized"},
        format="json",
        **auth_header(second_key),
    )

    assert hidden.status_code == 404
    assert hidden.json() == {"detail": "API key not found"}
    assert rotate.status_code == 404
    assert rotate.json() == {"detail": "API key not found"}
    assert APIKey.objects.get(pk=first_key_id).revoked_at is None
    assert Workspace.objects.get(pk=first_workspace["id"]).slug == "first"
    assert (
        api_client.get(
            "/api/v1/workspaces/me",
            **auth_header(first_key),
        ).json()["id"]
        == first_workspace["id"]
    )
    assert second_workspace["slug"] == "second"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("payload", "field_name", "error_type", "message", "context", "input_value"),
    [
        ({"slug": "example"}, "name", "missing", "Field required", None, {"slug": "example"}),
        (
            {"name": "", "slug": "bad"},
            "name",
            "string_too_short",
            "String should have at least 1 character",
            {"min_length": 1},
            "",
        ),
        (
            {"name": 123, "slug": "bad"},
            "name",
            "string_type",
            "Input should be a valid string",
            None,
            123,
        ),
        (
            {"name": "Valid name", "slug": "Uppercase"},
            "slug",
            "string_pattern_mismatch",
            "String should match pattern '^[a-z0-9]+(?:-[a-z0-9]+)*$'",
            {"pattern": "^[a-z0-9]+(?:-[a-z0-9]+)*$"},
            "Uppercase",
        ),
        (
            {"name": "x" * 201, "slug": "too-long-name"},
            "name",
            "string_too_long",
            "String should have at most 200 characters",
            {"max_length": 200},
            "x" * 201,
        ),
    ],
)
def test_workspace_validation_retains_422_detail_envelope(
    api_client: APIClient,
    provisioning_token: str,
    payload: dict,
    field_name: str,
    error_type: str,
    message: str,
    context: dict | None,
    input_value: object,
) -> None:
    response = api_client.post(
        "/api/v1/workspaces",
        payload,
        format="json",
        **auth_header(provisioning_token),
    )

    assert response.status_code == 422
    expected_error = {
        "type": error_type,
        "loc": ["body", field_name],
        "msg": message,
        "input": input_value,
    }
    if context is not None:
        expected_error["ctx"] = context
    assert response.json() == {"detail": [expected_error]}
    assert Workspace.objects.count() == 0


@pytest.mark.django_db
def test_whitespace_workspace_name_is_not_trimmed(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    response = provision_workspace(api_client, provisioning_token, " ", "whitespace")

    assert response.status_code == 201
    assert response.json()["workspace"]["name"] == " "


@pytest.mark.django_db
def test_duplicate_workspace_slug_returns_409(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    create_workspace(api_client, provisioning_token, "First", "duplicate")

    response = provision_workspace(api_client, provisioning_token, "Second", "duplicate")

    assert response.status_code == 409
    assert response.json() == {"detail": "Workspace slug already exists"}


def test_workspace_authentication_is_documented_in_openapi(api_client: APIClient) -> None:
    schema = api_client.get("/api/schema/")

    assert schema.status_code == 200
    document = schema.json()
    assert "/api/v1/workspaces" in document["paths"]
    assert "/api/v1/workspaces/me" in document["paths"]
    assert document["paths"]["/api/v1/workspaces/me"]["get"]["security"] == [
        {"WorkspaceBearer": []}
    ]
    assert document["paths"]["/api/v1/workspaces"]["post"]["security"] == [
        {"ProvisioningBearer": []}
    ]

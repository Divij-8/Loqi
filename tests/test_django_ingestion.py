import csv
import io
import json
from uuid import UUID

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.companies.models import Company
from apps.contacts.models import Contact
from apps.ingestion.models import DataSource, ImportBatch
from apps.leads.models import Lead
from apps.workspaces.models import Workspace

PROVISIONING_TOKEN = "test-django-provisioning-token"
MAPPING = {
    "company.name": "Account",
    "company.domain": "Domain",
    "contact.first_name": "First",
    "contact.business_email": "Work Email",
    "contact.phone_number": "Phone",
}


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def provisioning_token(settings) -> str:
    settings.LOQI_PROVISIONING_TOKEN = PROVISIONING_TOKEN
    return PROVISIONING_TOKEN


def create_workspace(client: APIClient, token: str, slug: str) -> tuple[Workspace, str]:
    response = client.post(
        "/api/v1/workspaces",
        {"name": slug.title(), "slug": slug},
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {token}",
    )
    assert response.status_code == 201
    body = response.json()
    return Workspace.objects.get(pk=body["workspace"]["id"]), body["api_key"]


def csv_content(
    headers: list[str],
    rows: list[list[str]],
    *,
    bom: bool = False,
) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    content = output.getvalue().encode("utf-8")
    return b"\xef\xbb\xbf" + content if bom else content


def upload(
    client: APIClient,
    api_key: str,
    content: bytes,
    mapping: dict[str, str] = MAPPING,
    policy: str | None = None,
    *,
    idempotency_key: str | None = None,
    data_source_id: str | None = None,
    filename: str = "leads.csv",
):
    data = {
        "file": SimpleUploadedFile(filename, content, content_type="text/csv"),
        "column_mapping": json.dumps(mapping),
    }
    if policy is not None:
        data["duplicate_policy"] = policy
    if data_source_id is not None:
        data["data_source_id"] = data_source_id
    headers = {"HTTP_AUTHORIZATION": f"Bearer {api_key}"}
    if idempotency_key is not None:
        headers["HTTP_IDEMPOTENCY_KEY"] = idempotency_key
    return client.post("/api/v1/imports", data=data, format="multipart", **headers)


def example_csv(
    company: str = "Example Incorporated",
    domain: str = "example.test",
    first: str = "Ada",
    email: str = "ada@example.test",
    phone: str = "",
) -> bytes:
    return csv_content(
        ["Account", "Domain", "First", "Work Email", "Phone"],
        [[company, domain, first, email, phone]],
    )


@pytest.mark.django_db
@pytest.mark.parametrize("bom", [False, True])
def test_csv_import_accepts_utf8_and_bom_and_persists_provenance(
    api_client: APIClient,
    provisioning_token: str,
    bom: bool,
) -> None:
    workspace, api_key = create_workspace(
        api_client, provisioning_token, f"utf8-{str(bom).lower()}"
    )
    content = csv_content(
        ["Account", "Domain", "First", "Work Email", "Phone"],
        [
            [
                "  München\t Büro ",
                "HTTPS://WWW.Example.TEST/path",
                " Ada ",
                "ADA@Example.TEST",
                "+1 (415) 555-2671",
            ]
        ],
        bom=bom,
    )

    response = upload(api_client, api_key, content)

    assert response.status_code == 201
    result = response.json()
    assert set(result) == {
        "id",
        "data_source_id",
        "source_reference",
        "status",
        "total_records",
        "accepted_records",
        "rejected_records",
        "duplicate_records",
        "row_results",
        "created_at",
        "finished_at",
    }
    assert result["status"] == "completed"
    assert result["total_records"] == result["accepted_records"] == 1
    assert result["rejected_records"] == result["duplicate_records"] == 0
    assert result["source_reference"] == "leads.csv"
    assert result["finished_at"] is not None
    assert result["row_results"] == []

    company = Company.objects.get(workspace=workspace)
    contact = Contact.objects.get(workspace=workspace)
    lead = Lead.objects.get(workspace=workspace)
    batch = ImportBatch.objects.get(pk=result["id"], workspace=workspace)
    source = DataSource.objects.get(pk=result["data_source_id"], workspace=workspace)
    assert source.name == "CSV file uploads"
    assert source.provider == "csv"
    assert company.name == "München Büro"
    assert company.domain == "example.test"
    assert company.source_values["company.name"] == "  München\t Büro "
    assert company.source_values["company.domain"] == "HTTPS://WWW.Example.TEST/path"
    assert contact.first_name == "Ada"
    assert contact.business_email == "ada@example.test"
    assert contact.phone_number == "+14155552671"
    assert contact.company_id == company.pk
    assert contact.source_values["contact.business_email"] == "ADA@Example.TEST"
    assert lead.company_id == company.pk
    assert lead.contact_id == contact.pk
    assert lead.data_source_id == source.pk
    assert lead.import_batch_id == batch.pk
    assert batch.workspace_id == workspace.pk


@pytest.mark.django_db
def test_invalid_rows_are_reported_without_echoing_source_values(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    _, api_key = create_workspace(api_client, provisioning_token, "invalid-rows")
    content = csv_content(
        ["Account", "Domain", "First", "Work Email", "Phone"],
        [
            ["Good Co", "good.example", "Valid", "valid@good.example", ""],
            ["Bad Co", "bad.example", "Private Name", "private-value", ""],
            ["Short Row"],
        ],
    )

    response = upload(api_client, api_key, content)

    assert response.status_code == 201
    result = response.json()
    assert result["status"] == "completed"
    assert result["total_records"] == 3
    assert result["accepted_records"] == 1
    assert result["rejected_records"] == 2
    assert result["duplicate_records"] == 0
    assert [item["row_number"] for item in result["row_results"]] == [3, 4]
    assert {item["code"] for item in result["row_results"]} == {
        "invalid_field",
        "column_count_mismatch",
    }
    assert "private-value" not in response.content.decode()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("content", "mapping", "error_code"),
    [
        (b"", {"company.name": "Account"}, "empty_file"),
        (
            b"Account,Email\r\nExample,person@example.test\r\n",
            {"company.name": "Missing"},
            "mapped_columns_missing",
        ),
        (
            b"Account,Email\r\n",
            {"company.name": "Account", "contact.business_email": "Email"},
            "no_data_rows",
        ),
        (
            b"\xff\xfeinvalid",
            {"company.name": "Account"},
            "invalid_encoding",
        ),
    ],
)
def test_file_level_validation_is_persisted_as_failed_batch(
    api_client: APIClient,
    provisioning_token: str,
    content: bytes,
    mapping: dict[str, str],
    error_code: str,
) -> None:
    workspace, api_key = create_workspace(
        api_client, provisioning_token, f"file-error-{error_code.replace('_', '-')}"
    )

    response = upload(api_client, api_key, content, mapping)

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["row_results"][-1]["code"] == error_code
    batch = ImportBatch.objects.get(pk=body["id"], workspace=workspace)
    assert batch.finished_at is not None
    assert batch.status == ImportBatch.Status.FAILED


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("mapping", "expected_status", "expected_detail"),
    [
        ("not-json", 422, "Column mapping must be a JSON object."),
        ("[]", 422, "Column mapping must be a non-empty JSON object."),
        (
            json.dumps({"company.unknown": "Account"}),
            422,
            "Column mapping contains unsupported fields or empty column names.",
        ),
    ],
)
def test_invalid_column_mapping_returns_api_error_contract(
    api_client: APIClient,
    provisioning_token: str,
    mapping: str,
    expected_status: int,
    expected_detail: str,
) -> None:
    _, api_key = create_workspace(api_client, provisioning_token, "invalid-mapping")
    data = {
        "file": SimpleUploadedFile("leads.csv", b"Account\nExample\n"),
        "column_mapping": mapping,
    }

    response = api_client.post(
        "/api/v1/imports",
        data=data,
        format="multipart",
        HTTP_AUTHORIZATION=f"Bearer {api_key}",
    )

    assert response.status_code == expected_status
    assert response.json() == {"detail": expected_detail}


@pytest.mark.django_db
def test_required_form_fields_and_invalid_duplicate_policy_use_422(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    _, api_key = create_workspace(api_client, provisioning_token, "invalid-form")
    missing = api_client.post(
        "/api/v1/imports",
        data={},
        format="multipart",
        HTTP_AUTHORIZATION=f"Bearer {api_key}",
    )
    invalid_policy = upload(
        api_client,
        api_key,
        example_csv(),
        policy="invalid",
    )

    assert missing.status_code == 422
    assert missing.json() == {
        "detail": [
            {
                "type": "missing",
                "loc": ["body", "file"],
                "msg": "Field required",
                "input": None,
            },
            {
                "type": "missing",
                "loc": ["body", "column_mapping"],
                "msg": "Field required",
                "input": None,
            },
        ]
    }
    assert invalid_policy.status_code == 422
    assert invalid_policy.json() == {
        "detail": [
            {
                "type": "enum",
                "loc": ["body", "duplicate_policy"],
                "msg": "Input should be 'skip', 'update' or 'report_conflict'",
                "input": "invalid",
                "ctx": {"expected": "'skip', 'update' or 'report_conflict'"},
            }
        ]
    }


@pytest.mark.django_db
def test_non_csv_oversized_file_and_invalid_idempotency_key_are_rejected(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    _, api_key = create_workspace(api_client, provisioning_token, "upload-limits")
    non_csv = upload(api_client, api_key, b"not csv", filename="leads.txt")
    oversized = upload(api_client, api_key, b"x" * (10 * 1024 * 1024 + 1))
    invalid_key = upload(api_client, api_key, example_csv(), idempotency_key=" " * 3)

    assert non_csv.status_code == 415
    assert non_csv.json() == {"detail": "Only CSV uploads are supported"}
    assert oversized.status_code == 413
    assert oversized.json() == {"detail": "CSV upload exceeds the 10 MiB limit"}
    assert invalid_key.status_code == 422
    assert invalid_key.json() == {"detail": "Idempotency-Key must contain 1 to 128 characters"}


@pytest.mark.django_db
def test_more_than_ten_thousand_rows_fails_and_tracks_all_rows(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    _, api_key = create_workspace(api_client, provisioning_token, "row-limit")
    content = csv_content(
        ["Account"],
        [[f"Company {index}"] for index in range(10_001)],
    )

    response = upload(api_client, api_key, content, {"company.name": "Account"})

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["total_records"] == 10_001
    assert body["rejected_records"] == 10_001
    assert body["accepted_records"] == body["duplicate_records"] == 0
    assert body["row_results"][-1]["code"] == "row_limit_exceeded"
    assert len(body["row_results"]) == 10_001
    assert Company.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("policy", "accepted", "rejected", "duplicates", "company_name", "first_name"),
    [
        ("skip", 0, 0, 1, "Original Co", "Ari"),
        ("update", 1, 0, 0, "Updated Co", "Aria"),
        ("report_conflict", 0, 1, 0, "Original Co", "Ari"),
    ],
)
def test_duplicate_policies_preserve_api_behavior(
    api_client: APIClient,
    provisioning_token: str,
    policy: str,
    accepted: int,
    rejected: int,
    duplicates: int,
    company_name: str,
    first_name: str,
) -> None:
    workspace, api_key = create_workspace(
        api_client, provisioning_token, f"duplicate-{policy.replace('_', '-')}"
    )
    initial = upload(
        api_client,
        api_key,
        example_csv("Original Co", "original.example", "Ari", "ari@original.example"),
    )
    repeated = upload(
        api_client,
        api_key,
        example_csv("Updated Co", "ORIGINAL.EXAMPLE", "Aria", "ARI@ORIGINAL.EXAMPLE"),
        policy=policy,
    )

    assert initial.status_code == repeated.status_code == 201
    result = repeated.json()
    assert result["accepted_records"] == accepted
    assert result["rejected_records"] == rejected
    assert result["duplicate_records"] == duplicates
    assert Company.objects.get(workspace=workspace).name == company_name
    assert Contact.objects.get(workspace=workspace).first_name == first_name
    if policy == "report_conflict":
        assert result["row_results"][0]["code"] == "duplicate_conflict"


@pytest.mark.django_db
def test_skip_can_add_a_new_contact_to_an_existing_company(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    workspace, api_key = create_workspace(api_client, provisioning_token, "new-contact")
    upload(api_client, api_key, example_csv("Original Co", "original.example"))
    response = upload(
        api_client,
        api_key,
        example_csv("Updated Co", "ORIGINAL.EXAMPLE", "Grace", "grace@original.example"),
        policy="skip",
    )

    assert response.status_code == 201
    assert response.json()["accepted_records"] == 1
    assert response.json()["duplicate_records"] == 0
    assert Company.objects.filter(workspace=workspace).count() == 1
    assert Contact.objects.filter(workspace=workspace).count() == 2
    assert Lead.objects.filter(workspace=workspace).count() == 2
    assert Company.objects.get(workspace=workspace).name == "Original Co"


@pytest.mark.django_db
def test_source_record_ids_and_company_references_are_workspace_scoped(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    first_workspace, first_key = create_workspace(api_client, provisioning_token, "reference-owner")
    second_workspace, second_key = create_workspace(
        api_client, provisioning_token, "reference-guest"
    )
    owner_import = upload(api_client, first_key, example_csv())
    owner_company = Company.objects.get(workspace=first_workspace)
    forged = csv_content(
        ["Company ID", "Email"],
        [[str(owner_company.pk), "attacker@target.test"]],
    )

    response = upload(
        api_client,
        second_key,
        forged,
        {"company.id": "Company ID", "contact.business_email": "Email"},
    )
    hidden_batch = api_client.get(
        f"/api/v1/imports/{owner_import.json()['id']}",
        HTTP_AUTHORIZATION=f"Bearer {second_key}",
    )

    assert response.status_code == 201
    assert response.json()["rejected_records"] == 1
    assert response.json()["row_results"][0]["code"] == "company_not_found"
    assert hidden_batch.status_code == 404
    assert Company.objects.filter(workspace=second_workspace).count() == 0
    assert Contact.objects.filter(workspace=second_workspace).count() == 0
    assert Lead.objects.filter(workspace=second_workspace).count() == 0


@pytest.mark.django_db
def test_source_record_ids_are_duplicate_identity_keys(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    workspace, api_key = create_workspace(api_client, provisioning_token, "source-record")
    mapping = {
        "company.name": "Account",
        "company.source_record_id": "External company key",
        "contact.business_email": "Email",
        "contact.source_record_id": "External contact key",
    }
    content = csv_content(
        ["Account", "External company key", "Email", "External contact key"],
        [["Stable Co", "co-1", "person@stable.example", "person-1"]],
    )

    first = upload(api_client, api_key, content, mapping)
    repeated = upload(api_client, api_key, content, mapping)

    assert first.status_code == repeated.status_code == 201
    assert first.json()["accepted_records"] == 1
    assert repeated.json()["duplicate_records"] == 1
    assert repeated.json()["row_results"][0]["code"] == "duplicate_skipped"
    assert Company.objects.filter(workspace=workspace).count() == 1
    assert Contact.objects.filter(workspace=workspace).count() == 1


@pytest.mark.django_db
def test_custom_data_source_is_scoped_active_and_recorded_on_batch(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    workspace, api_key = create_workspace(api_client, provisioning_token, "custom-source")
    source = DataSource.objects.create(
        workspace=workspace,
        name="Purchased data",
        provider="external",
    )
    response = upload(
        api_client,
        api_key,
        example_csv(),
        data_source_id=str(source.pk),
    )
    foreign_workspace, _foreign_key = create_workspace(
        api_client, provisioning_token, "foreign-source"
    )
    foreign_source = DataSource.objects.create(
        workspace=foreign_workspace,
        name="Private source",
        provider="external",
    )
    cross_workspace = upload(
        api_client,
        api_key,
        example_csv(),
        data_source_id=str(foreign_source.pk),
    )
    inactive_source = DataSource.objects.create(
        workspace=workspace,
        name="Inactive source",
        provider="external",
        is_active=False,
    )
    inactive = upload(
        api_client,
        api_key,
        example_csv(),
        data_source_id=str(inactive_source.pk),
    )
    malformed = upload(
        api_client,
        api_key,
        example_csv(),
        data_source_id="not-a-uuid",
    )

    assert response.status_code == 201
    assert response.json()["data_source_id"] == str(source.pk)
    assert ImportBatch.objects.get(pk=response.json()["id"]).data_source_id == source.pk
    assert cross_workspace.status_code == inactive.status_code == malformed.status_code == 404
    assert foreign_workspace.api_keys.count() == 1


@pytest.mark.django_db
def test_idempotent_replay_returns_original_batch_and_does_not_reapply_update(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    workspace, api_key = create_workspace(api_client, provisioning_token, "idempotency")
    initial = upload(api_client, api_key, example_csv("Original Co", "retry.example"))
    initial_batch = initial.json()
    update_content = example_csv("Updated Co", "retry.example", "Aria")
    first = upload(
        api_client,
        api_key,
        update_content,
        policy="update",
        idempotency_key="request-123",
    )
    company = Company.objects.get(workspace=workspace)
    company.name = "Changed after import"
    company.save()

    replay = upload(
        api_client,
        api_key,
        update_content,
        policy="update",
        idempotency_key="request-123",
    )

    assert initial_batch["accepted_records"] == 1
    assert first.status_code == 201
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert Company.objects.get(workspace=workspace).name == "Changed after import"
    assert ImportBatch.objects.filter(workspace=workspace).count() == 2


@pytest.mark.django_db
def test_idempotency_conflicts_on_changed_payload_but_is_workspace_scoped(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    first_workspace, first_key = create_workspace(
        api_client, provisioning_token, "idempotency-first"
    )
    second_workspace, second_key = create_workspace(
        api_client, provisioning_token, "idempotency-second"
    )
    first = upload(
        api_client,
        first_key,
        example_csv(),
        idempotency_key="same-key",
    )
    changed = upload(
        api_client,
        first_key,
        example_csv("Different Co", "different.example"),
        idempotency_key="same-key",
    )
    other_workspace = upload(
        api_client,
        second_key,
        example_csv(),
        idempotency_key="same-key",
    )

    assert first.status_code == other_workspace.status_code == 201
    assert changed.status_code == 409
    assert changed.json() == {
        "detail": "Idempotency-Key was already used with a different request."
    }
    assert ImportBatch.objects.filter(workspace=first_workspace).count() == 1
    assert ImportBatch.objects.filter(workspace=second_workspace).count() == 1


@pytest.mark.django_db
def test_get_import_is_workspace_scoped_and_invalid_uuid_is_422(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    first_workspace, first_key = create_workspace(api_client, provisioning_token, "batch-owner")
    second_workspace, second_key = create_workspace(api_client, provisioning_token, "batch-reader")
    imported = upload(api_client, first_key, example_csv())
    batch_id = imported.json()["id"]

    owner_result = api_client.get(
        f"/api/v1/imports/{batch_id}",
        HTTP_AUTHORIZATION=f"Bearer {first_key}",
    )
    foreign_result = api_client.get(
        f"/api/v1/imports/{batch_id}",
        HTTP_AUTHORIZATION=f"Bearer {second_key}",
    )
    invalid_id = api_client.get(
        "/api/v1/imports/not-a-uuid",
        HTTP_AUTHORIZATION=f"Bearer {second_key}",
    )

    assert owner_result.status_code == 200
    assert owner_result.json() == imported.json()
    assert foreign_result.status_code == 404
    assert foreign_result.json() == {"detail": "Import batch not found"}
    assert invalid_id.status_code == 422
    assert invalid_id.json() == {
        "detail": [
            {
                "type": "uuid_parsing",
                "loc": ["path", "batch_id"],
                "msg": "Input should be a valid UUID, invalid character: found `n` at 0",
                "input": "not-a-uuid",
                "ctx": {"error": "invalid character: found `n` at 0"},
            }
        ]
    }
    assert ImportBatch.objects.filter(workspace=first_workspace).count() == 1
    assert ImportBatch.objects.filter(workspace=second_workspace).count() == 0


@pytest.mark.django_db
def test_unexpected_failure_rolls_back_batch_source_and_records(
    api_client: APIClient,
    provisioning_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace, api_key = create_workspace(api_client, provisioning_token, "rollback")

    def fail_after_batch_creation(*args, **kwargs):
        raise RuntimeError("unexpected import failure")

    monkeypatch.setattr("apps.ingestion.services._process_record", fail_after_batch_creation)
    with pytest.raises(RuntimeError, match="unexpected import failure"):
        upload(api_client, api_key, example_csv())

    assert DataSource.objects.filter(workspace=workspace).count() == 0
    assert ImportBatch.objects.filter(workspace=workspace).count() == 0
    assert Company.objects.filter(workspace=workspace).count() == 0
    assert Contact.objects.filter(workspace=workspace).count() == 0
    assert Lead.objects.filter(workspace=workspace).count() == 0


@pytest.mark.django_db
def test_api_authentication_is_required_for_import_and_retrieval(
    api_client: APIClient,
) -> None:
    missing = api_client.post(
        "/api/v1/imports",
        data={
            "file": SimpleUploadedFile("leads.csv", example_csv()),
            "column_mapping": json.dumps(MAPPING),
        },
        format="multipart",
    )
    missing_batch = api_client.get(f"/api/v1/imports/{UUID(int=1)}")

    assert missing.status_code == missing_batch.status_code == 401
    assert missing.headers["WWW-Authenticate"] == "Bearer"
    assert missing_batch.headers["WWW-Authenticate"] == "Bearer"
    assert DataSource.objects.count() == ImportBatch.objects.count() == 0


@pytest.mark.django_db
def test_authenticated_workspace_is_not_taken_from_multipart_fields(
    api_client: APIClient,
    provisioning_token: str,
) -> None:
    first_workspace, _ = create_workspace(api_client, provisioning_token, "workspace-first")
    second_workspace, second_key = create_workspace(
        api_client, provisioning_token, "workspace-second"
    )
    data = {
        "file": SimpleUploadedFile("leads.csv", example_csv()),
        "column_mapping": json.dumps(MAPPING),
        "workspace_id": str(first_workspace.pk),
    }

    response = api_client.post(
        "/api/v1/imports",
        data=data,
        format="multipart",
        HTTP_AUTHORIZATION=f"Bearer {second_key}",
    )

    assert response.status_code == 201
    assert ImportBatch.objects.get(pk=response.json()["id"]).workspace_id == second_workspace.pk
    assert Company.objects.filter(workspace=first_workspace).count() == 0
    assert Company.objects.filter(workspace=second_workspace).count() == 1


def test_import_routes_are_documented_with_workspace_authentication(
    api_client: APIClient,
) -> None:
    schema = api_client.get("/api/schema/")

    assert schema.status_code == 200
    document = schema.json()
    assert "/api/v1/imports" in document["paths"]
    assert "/api/v1/imports/{batch_id}" in document["paths"]
    upload_operation = document["paths"]["/api/v1/imports"]["post"]
    assert upload_operation["security"] == [{"WorkspaceBearer": []}]
    assert set(upload_operation["requestBody"]["content"]) == {"multipart/form-data"}
    assert any(
        parameter["name"] == "Idempotency-Key" and parameter["in"] == "header"
        for parameter in upload_operation["parameters"]
    )

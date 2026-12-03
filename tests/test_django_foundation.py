import json

import pytest
from django.conf import settings
from django.db import connection
from django.test import Client as DjangoClient
from rest_framework.exceptions import ValidationError

from config.api_exceptions import api_exception_handler


@pytest.fixture
def django_client():
    return DjangoClient()


def assert_database_configuration_isolated() -> None:
    database = settings.DATABASES["default"]
    if database["ENGINE"] == "django.db.backends.sqlite3":
        assert "mode=memory" in database["NAME"]
    else:
        assert database["ENGINE"] == "django.db.backends.postgresql"
        assert database["NAME"].startswith("loqi_stage2_test_")
        assert database["TEST"]["NAME"].startswith("loqi_stage2_test_")


def test_django_project_imports_and_configuration_isolated() -> None:
    assert settings.DEBUG is False
    assert settings.USE_TZ is True
    assert_database_configuration_isolated()
    assert settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"] == []
    assert settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]


def test_health_endpoint_is_public_and_returns_only_status(django_client) -> None:
    response = django_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_schema_and_interactive_docs_are_available(django_client) -> None:
    schema = django_client.get("/api/schema/")
    swagger = django_client.get("/api/docs/")
    redoc = django_client.get("/api/redoc/")

    assert schema.status_code == 200
    schema_body = json.loads(schema.content)
    assert schema_body["info"]["title"] == (
        "Loqi Django API — Workspace Authentication, CSV Ingestion, Lead Search, and Scoring"
    )
    assert "/api/v1/health" in schema_body["paths"]
    assert swagger.status_code == 200
    assert b"swagger-ui" in swagger.content.lower()
    assert redoc.status_code == 200
    assert b"redoc" in redoc.content.lower()


def test_api_validation_errors_use_the_configured_detail_envelope() -> None:
    response = api_exception_handler(
        ValidationError({"name": ["This field is required."]}),
        {"request": None},
    )

    assert response.status_code == 422
    assert response.data == {"detail": {"name": ["This field is required."]}}


@pytest.mark.django_db
def test_isolated_database_connectivity_with_business_tables() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)

    tables = set(connection.introspection.table_names())
    business_tables = {
        "workspaces",
        "api_keys",
        "companies",
        "contacts",
        "leads",
        "data_sources",
        "import_batches",
        "custom_field_definitions",
        "custom_field_values",
        "scoring_configurations",
        "scoring_rules",
        "lead_scores",
    }
    assert_database_configuration_isolated()
    assert business_tables.issubset(tables)

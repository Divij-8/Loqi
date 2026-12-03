import os
import secrets
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _production_environment() -> dict[str, str]:
    environment = os.environ.copy()
    environment.update(
        {
            "DJANGO_ALLOWED_HOSTS": "loqi.example.test",
            "DJANGO_DB_ENGINE": "django.db.backends.postgresql",
            "DJANGO_DB_HOST": "127.0.0.1",
            "DJANGO_DB_NAME": "loqi_production_settings_test",
            "DJANGO_DB_PASSWORD": "test-only-database-password",
            "DJANGO_DB_PORT": "5432",
            "DJANGO_DB_USER": "loqi_settings_test",
            "DJANGO_DEBUG": "1",
            "DJANGO_SECRET_KEY": secrets.token_urlsafe(48),
            "DJANGO_SECURE_HSTS_SECONDS": "31536000",
            "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS": "1",
            "DJANGO_SECURE_HSTS_PRELOAD": "1",
            "LOQI_PROVISIONING_TOKEN": secrets.token_urlsafe(32),
        }
    )
    return environment


def _run_production_check(environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "manage.py",
            "check",
            "--deploy",
            "--tag",
            "security",
            "--settings=config.settings.production",
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_production_settings_fail_closed_without_secret_key() -> None:
    environment = _production_environment()
    environment.pop("DJANGO_SECRET_KEY")

    result = _run_production_check(environment)

    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY" in result.stderr


def test_production_security_deployment_checks_pass() -> None:
    result = _run_production_check(_production_environment())
    output = result.stdout + result.stderr

    assert result.returncode == 0, output
    assert "System check identified no issues" in output


def test_production_database_uses_verified_tls() -> None:
    environment = _production_environment()
    environment["DJANGO_SETTINGS_MODULE"] = "config.settings.production"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from django.conf import settings; "
                "print(settings.DATABASES['default']['OPTIONS']['sslmode'])"
            ),
        ],
        cwd=PROJECT_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "verify-full"


@pytest.mark.parametrize(
    "overrides",
    [
        {"DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS": "0"},
        {"DJANGO_SECURE_HSTS_SECONDS": "3600"},
    ],
)
def test_hsts_preload_rejects_incomplete_configuration(
    overrides: dict[str, str],
) -> None:
    environment = _production_environment()
    environment.update(overrides)

    result = _run_production_check(environment)

    assert result.returncode != 0
    assert "HSTS preload requires" in result.stderr

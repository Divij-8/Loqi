import os
import secrets

from django.core.exceptions import ImproperlyConfigured

from .base import *

DEBUG = False
SECRET_KEY = os.environ.get("DJANGO_TEST_SECRET_KEY") or secrets.token_urlsafe(32)
ALLOWED_HOSTS = ["testserver", "localhost"]

test_db_engine = os.environ.get(
    "DJANGO_TEST_DB_ENGINE",
    "django.db.backends.sqlite3",
)
test_db_name = os.environ.get("DJANGO_TEST_DB_NAME", ":memory:")
test_db_test_name = os.environ.get("DJANGO_TEST_DB_TEST_NAME")
if test_db_engine == "django.db.backends.postgresql":
    if not test_db_name.startswith("loqi_stage2_test_"):
        raise ImproperlyConfigured(
            "PostgreSQL model tests require DJANGO_TEST_DB_NAME to start with "
            "'loqi_stage2_test_'."
        )
    if not test_db_test_name or not test_db_test_name.startswith("loqi_stage2_test_"):
        raise ImproperlyConfigured(
            "PostgreSQL model tests require DJANGO_TEST_DB_TEST_NAME to start with "
            "'loqi_stage2_test_' so the generated test database is disposable."
        )

DATABASES = {
    "default": {
        "ENGINE": test_db_engine,
        "NAME": test_db_name,
        "USER": os.environ.get("DJANGO_TEST_DB_USER", ""),
        "PASSWORD": os.environ.get("DJANGO_TEST_DB_PASSWORD", ""),
        "HOST": os.environ.get("DJANGO_TEST_DB_HOST", ""),
        "PORT": os.environ.get("DJANGO_TEST_DB_PORT", ""),
        "CONN_MAX_AGE": 0,
        "TEST": {"NAME": test_db_test_name} if test_db_test_name else {},
    }
}

SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

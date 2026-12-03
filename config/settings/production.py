import os

from django.core.exceptions import ImproperlyConfigured

from .base import *

DEBUG = False

if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must contain at least 50 characters.")
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set DJANGO_ALLOWED_HOSTS to explicit production hostnames.")

database = DATABASES["default"]
if database["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production requires PostgreSQL.")
missing_database_settings = [
    name
    for name in ("NAME", "USER", "PASSWORD", "HOST")
    if not database.get(name)
]
if missing_database_settings:
    raise ImproperlyConfigured(
        "Set the production Django database environment variables: "
        + ", ".join(f"DJANGO_DB_{name}" for name in missing_database_settings)
    )
database["OPTIONS"] = {"sslmode": "verify-full"}
if ssl_root_cert := os.environ.get("DJANGO_DB_SSLROOTCERT"):
    database["OPTIONS"]["sslrootcert"] = ssl_root_cert
if not LOQI_PROVISIONING_TOKEN or len(LOQI_PROVISIONING_TOKEN) < 32:
    raise ImproperlyConfigured(
        "LOQI_PROVISIONING_TOKEN must contain at least 32 characters in production."
    )

CSRF_TRUSTED_ORIGINS = env_csv("DJANGO_CSRF_TRUSTED_ORIGINS")
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000"))
if SECURE_HSTS_SECONDS <= 0:
    raise ImproperlyConfigured("DJANGO_SECURE_HSTS_SECONDS must be greater than zero.")
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS")
SECURE_HSTS_PRELOAD = env_bool("DJANGO_SECURE_HSTS_PRELOAD")
if SECURE_HSTS_PRELOAD and (
    not SECURE_HSTS_INCLUDE_SUBDOMAINS or SECURE_HSTS_SECONDS < 31536000
):
    raise ImproperlyConfigured(
        "HSTS preload requires subdomain coverage and a one-year minimum max-age."
    )
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

if env_bool("DJANGO_TRUST_X_FORWARDED_PROTO"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Loqi Lead Generation Engine

Loqi is a Django and Django REST Framework application for multi-tenant B2B
lead generation. Its versioned REST API is the primary product interface; the
Next.js application in `frontend/` is a separate API consumer.

## Current capabilities

- Workspace provisioning and workspace-scoped API-key authentication.
- API-key creation, one-time secret display, rotation, and revocation.
- Workspace-isolated CSV ingestion with mapping, validation, duplicate
  handling, and idempotent retries.
- Workspace-scoped lead search with filtering, sorting, and pagination.
- Deterministic lead scoring, configurable rules and thresholds, persisted
  score snapshots, and synchronous batch rescoring.
- Django models and migrations with PostgreSQL-compatible tenant constraints.

Excel, external database providers, asynchronous jobs, exports, webhooks,
aggregate analytics, and human-user authentication are not implemented.

## Backend development

Requires Python 3.12 or later.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
$env:DJANGO_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(50))"
$env:DJANGO_DEBUG = "1"
$env:DJANGO_DB_ENGINE = "django.db.backends.sqlite3"
$env:DJANGO_DB_NAME = ".django-dev.sqlite3"
$env:LOQI_PROVISIONING_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
python manage.py migrate
python manage.py check
python manage.py runserver 127.0.0.1:8001
```

The development settings use SQLite by default. Production settings require
PostgreSQL, explicit allowed hosts, strong secrets, verified database TLS, and
HTTPS. Load production values from an approved secret manager. Do not run
migrations against an existing database without a verified backup and an
approved migration baseline.

`GET /api/v1/health` is public. Workspace provisioning at
`POST /api/v1/workspaces` requires the operator-configured
`LOQI_PROVISIONING_TOKEN`. Other versioned API routes require a workspace
API key in `Authorization: Bearer <api-key>`. Keys are high-entropy secrets;
only their SHA-256 digests are stored. A new secret is displayed only at
creation or rotation. Never put secrets in URLs, browser storage, or logs.

The generated API schema and interactive documentation are available at
`/api/schema/`, `/api/docs/`, and `/api/redoc/`.

## Frontend development

The Next.js frontend is a local-development-only, single-workspace client. It
has no production human-authentication bridge. Never expose a workspace key
through a `NEXT_PUBLIC_` variable or browser storage.

Start Django on `127.0.0.1:8001`, then in another PowerShell terminal:

```powershell
Copy-Item frontend\.env.example frontend\.env.local
# Set LOQI_API_KEY in frontend\.env.local using a local secret-management method.
Set-Location frontend
npm ci
npm run dev
```

The local proxy requires `NODE_ENV=development` and
`LOQI_ENABLE_LOCAL_SINGLE_WORKSPACE=true`, binds to localhost, and only forwards
to a localhost Django API origin.

## Validation

```powershell
python -m pytest
python -m ruff check .
python manage.py check
python manage.py makemigrations --check --dry-run
```

Frontend checks are available from `frontend/` with `npm run lint`,
`npm run typecheck`, `npm test`, and `npm run build`.

See [docs/architecture.md](docs/architecture.md) for the architecture,
security boundaries, and current limitations.

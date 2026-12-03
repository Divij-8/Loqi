# Loqi Architecture

## Product and scope

Loqi is a modular, API-first B2B lead-generation product. Django and Django
REST Framework are the only backend implementation. The API is the primary
product interface; the Next.js application is an API consumer and does not
contain a second business backend.

Sales AI, agent orchestration, MCP servers, outreach, CRM, proprietary
large-scale scraping, and unnecessary customer-facing functionality are out of
scope. The current backend provides workspace authentication, CSV ingestion,
lead search, and deterministic lead scoring.

## Architecture decisions

| Concern | Decision | Rationale |
| --- | --- | --- |
| Service shape | Django modular monolith | One deployable backend with explicit domain boundaries and no premature microservices. |
| API | Django REST Framework, versioned `/api/v1` routes | The REST API is the stable integration surface. |
| Persistence | Django ORM and Django migrations | Django owns the active application schema and migration history. |
| Production database | PostgreSQL | Composite tenant constraints, indexes, transactions, and production data use PostgreSQL semantics. |
| Tests | pytest, pytest-django, SQLite unit tests, PostgreSQL integration tests | Fast unit tests are complemented by database-level tenant and concurrency verification. |
| Browser client | Next.js App Router, TypeScript, Tailwind CSS | The frontend consumes API capabilities and does not duplicate domain logic. |
| Long-running work | Synchronous bounded requests today | Background workers and queues are deferred until an approved asynchronous requirement exists. |

## Application layout

- `config/`: Django settings, URL routing, ASGI/WSGI entry points, and
  API-wide exception handling.
- `apps/workspaces/`: workspace provisioning, API-key authentication and
  lifecycle, and workspace authorization.
- `apps/companies/`, `apps/contacts/`, and `apps/leads/`: tenant-owned business
  records and associations.
- `apps/ingestion/`: CSV parsing, mapping, normalization, validation,
  duplicate handling, import outcomes, and source attribution.
- `apps/search/`: workspace-scoped lead filters, ordering, and pagination.
- `apps/scoring/`: allowlisted deterministic rule evaluation, configuration,
  snapshots, explanations, and rescoring.
- `apps/custom_fields/`: typed custom-field definitions and values.
- `frontend/`: Next.js user interface and local-development API proxy.
- `tests/`: Django API, model, scoring, search, authentication, and PostgreSQL
  integration tests.

API views validate and translate HTTP requests. Domain operations and
multi-record transactions belong in services. Tenant scope must be passed from
authenticated request context into every read or write.

## Tenant isolation and API security

Every tenant-owned resource has a workspace identity. API-key authentication
resolves the workspace from a server-side credential; callers cannot select a
workspace by submitting an ID. Querysets and mutations must be scoped by this
authenticated workspace, and database composite foreign keys enforce
cross-workspace integrity even when application validation is bypassed.

API keys use the `lq_live_<key-id>_<secret>` format. Store only a cryptographic
digest of the secret, compare credentials safely, and return a cleartext key
only once during issuance or rotation. Key management operations are
workspace-scoped. Workspace provisioning uses a separate operator-configured
bearer token.

Never log authorization headers, API keys, provisioning tokens, or digests.
Production exposure requires verified secret redaction, rate limiting,
monitoring, audit controls, and tenant-isolation tests. Database constraints
complement application authorization; they do not replace it.

## Data domains

The Django apps own workspaces and keys, companies, contacts, leads, data
sources, imports, custom fields, scoring rules/configuration, and score
snapshots. Tenant-owned associations are protected by database constraints.
Preserve workspace relationships for companies, contacts, leads, import
sources, custom-field values, and score snapshots.

CSV ingestion is the current source adapter. It maps provider-neutral fields,
normalizes and validates input, records safe row outcomes and source
provenance, and applies workspace-scoped duplicate policies. Imports are
synchronous and bounded; Excel and external provider adapters are not
implemented.

Lead search derives workspace scope from authentication, combines supported
filters using AND semantics, applies a fixed sort allowlist, and uses bounded
database pagination. Lead detail, aggregate analytics, and import-list
endpoints are not implemented.

Scoring is deterministic and synchronous. Rules use explicit field/operator
allowlists and configured points; scores are bounded to 0–100, include
explanations, and are persisted as snapshots. Rule, configuration, or source
record changes can make a snapshot stale. Single-lead and bounded batch
operations explicitly refresh scores.

## Frontend boundary

The frontend uses a same-origin, route-allowlisted server-side proxy in local
development. A configured workspace API key remains server-side and is never
sent to browser storage. The proxy requires development mode, localhost
binding, and a localhost Django origin; it is not production authentication.

Django currently has no human accounts, browser sessions, OIDC, workspace
membership, or role model. Production browser access requires a separately
approved authentication and authorization design.

## Operations and limitations

Production settings require PostgreSQL, explicit allowed hosts, strong
secrets, verified database TLS, HTTPS redirects, and secure cookies. HSTS
subdomain and preload policies must be enabled only after domain-wide HTTPS
coverage is confirmed. Deployment infrastructure, automated backups, retention,
point-in-time recovery, monitoring, and restore drills must be verified outside
the application before production use.

The health endpoint reports process liveness, not database readiness. Current
imports, searches, and scoring are synchronous. There are no implemented
exports, asynchronous jobs, webhooks, usage accounting, or append-only audit
events.

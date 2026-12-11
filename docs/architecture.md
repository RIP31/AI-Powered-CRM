# Architecture

## Shape

A **modular monolith**: one FastAPI service, PostgreSQL as the system of record, Redis for
cache and job queues, and (from step 7) a Celery worker. There are no microservices, because
nothing in the requirements justifies the operational cost.

Code is grouped **by feature** (`app/modules/<feature>/`), not by layer. Each module has:

| File | Responsibility |
|---|---|
| `router.py` | HTTP only: parse input, call the service, shape the response |
| `schemas.py` | Pydantic request/response models |
| `models.py` | SQLAlchemy tables |
| `service.py` | Business rules, transactions, audit entries |

There's no generic repository layer, because SQLAlchemy 2.0 already provides one. Query
helpers get added where queries become complex.

## Multi-tenancy

Every business table carries `organization_id` (`OrganizationScopedMixin`). Services always
filter by the caller's organization. Postgres row-level security can be layered on later
without schema changes.

## Authorization

- Fixed roles (`admin`, `manager`, `sales_rep`) with a permission map in
  `app/core/permissions.py`. A database-driven permission editor is deliberately postponed.
- **Row scoping happens in the query layer** via `owner_scope(user, owner_column)`, so list
  endpoints and reports can't leak another rep's records. Out-of-scope records return 404.
- The current user is re-loaded from the database on each request, so deactivation and role
  changes apply immediately rather than when the token expires.

## Tokens

| Token | Lifetime | Storage | Notes |
|---|---|---|---|
| Access (JWT, HS256) | 15 min | frontend memory | carries `sub`, `org`, `role` |
| Refresh (opaque) | 14 days | httpOnly, SameSite=Strict cookie, scoped to `/api/v1/auth`; SHA-256 hash in DB | rotated on every use; reuse revokes the family |
| Invitation (opaque) | 72 h | hash in DB | single use |

Passwords use Argon2id (`pwdlib`). Failed logins return one generic message and take the same
time whether or not the email exists.

## Audit log

`audit_logs` is append-only and written **in the same transaction** as the change it records.
It stores before/after values as JSONB. Secret-looking fields are always redacted.

## Errors and logging

- Every error is RFC 9457 `application/problem+json` with `title`, `status`, `detail` and
  `instance`. Validation errors add an `errors` list.
- Logs are JSON lines with a per-request `X-Request-ID` (accepted from the client or generated)
  that's echoed back in the response.

## Database conventions

UUID primary keys (audit log uses a bigint identity), `timestamptz` everywhere, deterministic
constraint names, and case-insensitive unique emails via a `lower(email)` index. Every
migration must pass an upgrade → downgrade → upgrade round trip and show no drift from the
models (`tests/integration/test_migrations.py`).

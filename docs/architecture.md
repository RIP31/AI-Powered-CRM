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

## CRM records

```mermaid
erDiagram
  ACCOUNTS ||--o{ CONTACTS : employs
  ACCOUNTS ||--o{ DEALS : has
  CONTACTS ||--o{ DEALS : "primary contact"
  LEADS |o--o| CONTACTS : "converts to"
  LEADS |o--o| DEALS : "converts to"
  PIPELINES ||--o{ STAGES : contains
  STAGES ||--o{ DEALS : holds
  DEALS ||--o{ DEAL_STAGE_HISTORY : tracks
  LEADS ||--o{ ACTIVITIES : has
  CONTACTS ||--o{ ACTIVITIES : has
  ACCOUNTS ||--o{ ACTIVITIES : has
  DEALS ||--o{ ACTIVITIES : has
  USERS ||--o{ TASKS : "assigned"
  TASKS ||--o{ NOTIFICATIONS : triggers
```

- **Ownership:** accounts, contacts, leads, deals and activities have an `owner_id`, and every
  query goes through `scoped_select()`, which applies organization, soft-delete and role scope.
  Reps can only own records themselves. Managers can assign within their team, and Admins can
  assign to anyone. Only Admins and Managers can delete, and deletes are soft.
- **Activities** use real foreign keys to each parent plus `CHECK num_nonnulls(...) >= 1`, not a
  polymorphic `entity_type`/`entity_id`. A record's **timeline** shows every activity on it,
  whoever logged it: visibility follows the record.
- **Lead conversion** creates the contact, optionally an account and a deal, moves the lead's
  activities to the contact, and closes the lead in **one transaction**. If any step fails,
  nothing is kept.
- **Deals** change stage only through `move-stage`, which always writes `deal_stage_history`
  (the source for conversion rates and forecasting). Won/lost stages set `status` and
  `closed_at`, and a lost stage requires `lost_reason`. Database CHECK constraints keep
  `status` and `closed_at` consistent.
- **Pipeline board** totals and weighted value (amount × stage win probability) cover every
  deal the caller can see. Each column lists the 50 most recently updated deals.
- **Contacts** have one live email per organization (partial unique index on `lower(email)`).
  The check is org-wide, so a rep gets a conflict even for a contact they can't see.

## Background jobs

A Celery worker and a single beat scheduler share the backend image and use Redis as broker.
Jobs open their own short-lived async engine and call a service function, so the logic is
tested directly (`dispatch_due_reminders`). Reminders use `SELECT … FOR UPDATE SKIP LOCKED`,
so several workers never send the same reminder twice. Notifications are in-app.

## Email (step 15)

Outgoing email uses a transactional outbox. A service calls `mail.service.queue_email` inside
its own transaction, which adds an `email_messages` row, and calls `request_delivery()` after
committing. That wakes the worker through Celery. If Redis is down, beat's
`deliver-queued-emails` poll still picks the row up. The worker claims one due row at a time
with `FOR UPDATE SKIP LOCKED`, sends it through an `EmailSender`, and records the result. The
sender is `console` or `smtp`, using stdlib `smtplib`, and runs only in the worker. Errors are
classified as permanent (auth refused, 5xx) or transient (connection, 4xx). Transient errors
get backoff retries up to `EMAIL_MAX_ATTEMPTS`. Rows marked `sensitive` have their body replaced
once they are sent or have failed, so a reset link never sits in the database after use. The
API never returns email bodies. Admins have `/email/settings`, `/email/test` and
`/email/messages`.

## Passwords and email features (steps 16–17)

Password reset tokens live in `password_reset_tokens` (SHA-256 hash, 30-minute expiry, single
use; a new request invalidates older links). Reset and change both set
`users.password_changed_at` and revoke every refresh token. `get_current_user` rejects access
tokens whose `iat` is before `password_changed_at`, so other sessions end immediately, not when
their 15-minute token expires. Change password then issues fresh tokens for the current session.
Wrong current password is a 400, not a 401, so the client doesn't treat it as an expired
session.

Invitations, task reminders (unless `users.email_task_reminders` is off) and outreach all go
through the outbox. Reset and invitation emails are marked sensitive, because their links grant
access. `POST /email/send` derives the recipient from the record, queues the email and logs an
email activity in one transaction, and sets Reply-To to the sender.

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

## Frontend

- Vite + React 19 + TypeScript (strict) + Tailwind v4. Small in-house UI components rather than
  a component library, to keep the bundle and the dependency list small.
- API types are generated from the backend's OpenAPI schema (`npm run gen:api`), and
  `openapi-fetch` checks every path, parameter and body against them at compile time.
- Server state lives in TanStack Query; the only client state is the session (zustand).
- The access token is kept in memory only. On load, and on any 401, the client calls
  `/auth/refresh` once (single-flight, because refresh tokens rotate and a reused one revokes the
  family), then retries the request. A failed refresh signs the user out.
- Same-origin everywhere: Vite (dev) and nginx (Docker) proxy `/api`, so the SameSite=Strict
  refresh cookie works without CORS.
- Role checks in the UI only hide controls. The API enforces every permission.
- Pipeline moves update the board optimistically and roll back on error. Dropping on a lost stage
  asks for the reason first.

## Data, scoring and AI (steps 10–12)

- **Synthetic data** (`app/synthetic/`) is pure and seeded. The same generator feeds the seed
  command and model training, so the demo data and the model agree.
- **CSV import** (`app/modules/imports/`): parsing and validation are pure functions over the
  file. The service then checks for duplicates (against live leads and within the file) and
  checks owners against the caller's scope. Bad rows are reported, not fatal. The default is a
  dry run, and a real run writes one audit entry for the whole batch.
- **Scoring** (`app/modules/scoring/`): `features.py` is shared by training and serving, so they
  can't drift. The model is a small calibrated scikit-learn pipeline, loaded once per process. If
  the file is missing, scoring is switched off rather than crashing. Scores are stored on the lead
  (`score`, `score_factors`, `scored_at`, `score_model_version`) and recomputed in the same
  transaction as the change that affects them.
- **AI** (`app/modules/ai/`): a three-method `LLMProvider` protocol with Claude, Grok (xAI), Groq, Ollama and offline
  template implementations. The service only gathers facts from records the caller can see, which
  reuses the normal RBAC scoping, so another rep's lead returns 404. It then rate-limits, calls the
  provider and audits.

## Reports and forecast (step 13)

- **Reports** (`app/modules/reports/`) are read-only aggregate queries. They have no tables and
  no caching yet. Every query reuses `owner_scope`, so report numbers can never include records the
  caller couldn't open. Team leaderboards need the `reports:team` permission (managers and admins).
- **Funnel:** a deal "reached" a stage if its stage history or current stage is at or past it,
  and a won deal reached every open stage. Each stage's historical win rate is compared with its
  configured probability, to check the forecast's main assumption.
- **Forecast** is pipeline-weighted (amount × stage probability), bucketed by expected close
  month, with separate overdue and no-date buckets. This was the agreed MVP. A trained forecast
  model would need real closed-deal history first, and the calibration table shows when the
  simple model drifts.
- The seed walks each demo deal through the board, so stage history is realistic.

## Production hardening (step 14)

- **Topology:** Caddy (TLS) → nginx (SPA plus `/api` proxy) → uvicorn workers. Only Caddy publishes
  ports. Migrations are a one-shot `migrate` service that the API waits for.
- **Client IP:** Caddy overwrites `X-Forwarded-For`, nginx trusts it only from private networks
  (`real_ip`) and forwards just the client address, and uvicorn runs with `--proxy-headers`.
  Per-IP limits depend on this chain.
- **Rate limits** (`app/core/rate_limit.py`): Redis fixed windows shared by all workers, failing
  open. They are used for login, sign-up, invitation acceptance and AI drafts.
- **Settings guard:** `Settings` validates itself when `ENVIRONMENT=production` and lists every
  unsafe value at once.
- **Headers:** the API sets `nosniff`, `X-Frame-Options`, `Referrer-Policy`, plus `no-store` and a
  deny-all CSP on `/api`. nginx sets the SPA's CSP. Its headers live in one included file,
  because nginx drops server-level `add_header` in any location that sets its own.
- **CI** boots the production Compose file end to end, with a self-signed certificate for
  `localhost`, and checks HTTPS, health and the headers.

Details: [deployment.md](deployment.md), [security.md](security.md).

## Database conventions

UUID primary keys (audit log uses a bigint identity), `timestamptz` everywhere, deterministic
constraint names, and case-insensitive unique emails via a `lower(email)` index. Every
migration must pass an upgrade → downgrade → upgrade round trip and show no drift from the
models (`tests/integration/test_migrations.py`).

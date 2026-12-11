# AI-Powered CRM: Customer & Sales Intelligence Platform

A full-stack CRM with AI features: lead scoring, an LLM email assistant and sales forecasting.
It's a FastAPI modular monolith on PostgreSQL and Redis, with a React + TypeScript frontend.

> **Status:** steps 1–7 of 14 are done: the foundation, authentication and roles, and the core
> CRM backend (accounts, contacts, leads, deals and pipeline, activities, tasks, reminders).
> See [docs/roadmap.md](docs/roadmap.md).

## Quick start (Docker)

```bash
cp .env.example .env
# Set JWT_SECRET:  python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up --build
```

- App: http://localhost:8080 (create an organization on the sign-up page)
- API health: http://localhost:8000/health
- Interactive API docs: http://localhost:8000/docs

The backend applies database migrations on startup. `worker` runs background jobs and `beat`
schedules them (task reminders every `REMINDER_INTERVAL_SECONDS`).

## Local development (backend)

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/), PostgreSQL 16 and Redis 7
(or run only `docker compose up db redis`).

```bash
cd backend
uv sync
cp ../.env.example .env   # point DATABASE_URL/REDIS_URL at localhost, set JWT_SECRET
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

## Local development (frontend)

Requires Node 22+. With the backend running on :8000:

```bash
cd frontend
npm install
npm run dev               # http://localhost:5173, proxies /api to :8000
```

See [frontend/README.md](frontend/README.md) for checks and regenerating the API types.

### Backend checks

```bash
uv run pytest -q          # creates and migrates an isolated crm_test database
uv run ruff check . && uv run ruff format --check .
uv run mypy app
```

Tests need a Postgres user that can create databases. Override the URL with
`TEST_DATABASE_URL`.

## Project layout

```
backend/
  app/
    core/        config, db session, security, dependencies, permissions, errors, logging
    shared/      declarative base + mixins, pagination
    modules/     one package per feature: router.py, schemas.py, models.py, service.py
  migrations/    Alembic
  tests/         unit/ and integration/
  ml/            offline model training (from step 11)
frontend/
  src/
    api/         generated OpenAPI types, typed client with token refresh
    app/         router, route guards, query client
    components/  shared UI (buttons, forms, tables, modal) and the app layout
    features/    one folder per area: api.ts hooks + pages + forms
docs/            architecture and roadmap
```

## Authentication in brief

- `POST /api/v1/auth/register` creates a **new organization** with the caller as Admin.
  Everyone else joins through an Admin invitation (`POST /api/v1/users/invitations`, then
  `POST /api/v1/auth/accept-invitation`).
- Login returns a 15-minute access JWT. The refresh token lives in an httpOnly cookie,
  rotates on every use, and is stored hashed. Replaying an old refresh token revokes that
  login's whole token family.
- Roles: **Admin** (whole organization), **Manager** (their team), **Sales rep** (own records).
  Scoping is applied in queries, and records outside your scope return 404.

## Core CRM API (all under `/api/v1`)

| Resource | Endpoints |
|---|---|
| Accounts | CRUD, `GET /accounts/{id}/timeline` |
| Contacts | CRUD, `GET /contacts/{id}/timeline` |
| Leads | CRUD, `POST /leads/{id}/assign`, `POST /leads/{id}/convert`, timeline |
| Pipelines | `GET/POST /pipelines`, `GET /pipelines/{id}/board` |
| Deals | CRUD, `POST /deals/{id}/move-stage`, `GET /deals/{id}/stage-history`, timeline |
| Activities | CRUD (calls, emails, meetings, notes) |
| Tasks | CRUD, `POST /tasks/{id}/complete`, filters `overdue`, `due_after`, `due_before` |
| Notifications | `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all` |

Lists accept `limit`, `offset`, `q` (search) and `sort` (e.g. `-created_at`).

More detail: [docs/architecture.md](docs/architecture.md).

# AI-Powered CRM: Customer & Sales Intelligence Platform

A full-stack CRM with AI features: lead scoring, an LLM email assistant and sales forecasting.
It's a FastAPI modular monolith on PostgreSQL and Redis, with a React + TypeScript frontend.

> **Status:** all 14 planned steps are done. That covers the core CRM, the React app, demo data and
> CSV import, a demo lead-scoring model, an AI email assistant, reports with a pipeline-weighted
> forecast, and a hardened single-server production setup. See [docs/roadmap.md](docs/roadmap.md).

## Quick start (Docker)

```bash
cp .env.example .env
# Set JWT_SECRET:  python -c "import secrets; print(secrets.token_urlsafe(48))"
docker compose up --build
```

- App: http://localhost:8080 (create an organization on the sign-up page)
- API health: http://localhost:8000/health
- Interactive API docs: http://localhost:8000/docs
- Mailpit inbox (every email the app sends locally): http://localhost:8025

The backend applies database migrations on startup. `worker` runs background jobs and `beat`
schedules them (task reminders every `REMINDER_INTERVAL_SECONDS`, email delivery every
`EMAIL_POLL_INTERVAL_SECONDS`).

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
  ml/            offline training: train_lead_scoring.py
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
| Imports | `POST /imports/leads` (CSV, `dry_run=true` by default), `GET /imports/leads/template` |
| Scoring | `GET /scoring/model` (model card), `POST /scoring/rescore` (admin) |
| AI | `POST /ai/email-drafts`, `GET /ai/status` |
| Reports | `GET /reports/summary`, `/revenue`, `/funnel`, `/leads-by-source`, `/forecast`, `/rep-performance` (managers and admins); `start`/`end` dates |

Lists accept `limit`, `offset`, `q` (search) and `sort` (e.g. `-created_at`, `-score`).

## Demo data

```bash
docker compose exec -e DEMO_PASSWORD='choose-a-password' backend python -m app.seed
# or locally: cd backend && DEMO_PASSWORD=... uv run python -m app.seed --leads 1000
```

This creates a "Northwind Demo" organization with an admin, a manager, three reps, 400 leads,
about 140 converted deals, activities and tasks, and prints the logins. The data is synthetic and
deterministic (same `--seed`, same data). Without `DEMO_PASSWORD`, a random password is printed
once.

## Lead scoring (demo model)

Every open lead gets a 0–100 score, a hot/warm/cold band and the factors behind it. The score
updates when the lead or its activities change.

- **Training:** `cd backend && uv run python -m ml.train_lead_scoring`. This generates 20,000
  synthetic leads, compares logistic regression, random forest and gradient boosting with 5-fold
  cross-validation, calibrates the winner and writes `app/modules/scoring/model/` (a 5 KB model
  plus `model_card.json`).
- **Results (held-out test set):** logistic regression won (CV ROC AUC 0.732, compared with 0.720
  for random forest and 0.724 for gradient boosting). Its test ROC AUC is 0.737, against a ceiling
  of 0.801 from the true probabilities that generated the data. A linear model wins because the
  hidden rule behind the synthetic data is itself logistic. On real data, re-run the comparison.
- **Why "demo model":** the data is synthetic, so the numbers prove the pipeline works, not
  that it predicts real customers. The UI labels the score that way.
- **Explanations:** each factor is how far the score moves when that part of the lead is set to
  a typical lead's value. This is model-agnostic and cheap.
- **Gradient boosting** is scikit-learn's `HistGradientBoostingClassifier` rather than XGBoost.
  It's the same family of algorithm without a large native dependency.

## AI email assistant

"Draft email" on a lead, contact or deal writes a draft from the record and its recent
activity. You edit it, then **Send** it, copy it, or log it as an email activity. Send emails
the record's own address (a deal uses its contact's), never an address typed into the request,
so the app can't be used to mail arbitrary people. Replies go to the sender (Reply-To), the
email is logged on the record's timeline, and sends are capped per user
(`EMAILS_PER_USER_PER_HOUR`).

| `LLM_PROVIDER` | Needs | Notes |
|---|---|---|
| `template` (default) | nothing | Deterministic offline drafts, so the feature always works |
| `anthropic` | `ANTHROPIC_API_KEY` | Claude (`claude-opus-5-5` by default) with validated structured output |
| `grok` | `XAI_API_KEY` | xAI's Grok (`grok-4.7` by default) via the Responses API with a strict JSON schema |
| `groq` | `GROQ_API_KEY` | Groq (groq.com; `openai/gpt-oss-120b` by default) via its OpenAI-compatible API with a strict JSON schema |
| `ollama` | a running Ollama server | Local model, JSON output constrained to the draft schema |

To switch to a real model and check that it works, follow [docs/ai-setup.md](docs/ai-setup.md).
In short: set the provider in `.env`, restart, then run
`docker compose exec backend python -m app.ai_check`. It makes one real draft and prints OK, or
what's wrong and how to fix it.

CRM fields are treated as untrusted. They go inside tagged blocks that the model is told never
to obey. Drafts are rate-limited per user (`AI_DRAFTS_PER_HOUR`) and audited, recording the
provider and model but not the content.

## Passwords and emails people receive

- **Forgot password** (`/forgot-password`) emails a single-use link that expires after
  `PASSWORD_RESET_TTL_MINUTES` (30). The answer is the same whether or not the address has an
  account, requests are rate-limited per email and per IP, and only a hash of the token is
  stored.
- **Change password** is in Settings and needs the current password.
- A reset or change signs the user out everywhere: refresh tokens are revoked and access tokens
  issued before the change stop working at once. A "your password was changed" email follows.
- **Invitations** are emailed to the invitee, and the admin still sees a copy-link fallback.
- **Task reminders** are emailed as well as shown in the app. Each user can turn the emails off
  in Settings.

## Outgoing email

Emails are written to an outbox table (`email_messages`) in the same transaction as the change
that causes them, then the worker sends them. A failed send is retried with backoff (1, 5, then
30 minutes) up to `EMAIL_MAX_ATTEMPTS`. Rejections that won't fix themselves, such as a bad
password or an unknown mailbox, fail at once. Bodies of sensitive emails, such as password reset
links, are wiped once delivery finishes.

| `EMAIL_BACKEND` | Needs | Notes |
|---|---|---|
| `console` (default without `.env`) | nothing | Logs each email (body hidden in production) |
| `smtp` | `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, optional login | Any provider: Gmail app password, Brevo, Amazon SES, Resend, Mailgun |

`.env.example` points at the **Mailpit** container, so locally every email shows up at
http://localhost:8025 and nothing reaches a real inbox. Admins can check the setup with
`POST /api/v1/email/test`, which emails the caller, and see delivery status with
`GET /api/v1/email/messages`.

For real delivery, use a sending domain with SPF and DKIM records set up at your provider, or
mail is likely to land in spam.

## Reports and forecast

The Reports page (`/reports`) shows:

- **KPIs** for a period (30 or 90 days, 12 months, or year to date), each compared with the
  period before: won revenue, deals won, win rate, average deal size, sales cycle, new leads,
  lead conversion, and the open pipeline.
- **Forecast:** open deals grouped by expected close month. *Weighted* is the amount × the
  stage's win probability. *Committed* is deals at stages of 75% or higher. *Best case* is
  everything open. Deals whose close date has passed go in an **Overdue** bucket instead of
  being counted as this month's revenue.
- **Revenue by month, pipeline funnel, leads by source**, and a **team leaderboard** for
  managers and admins.
- **"Are the stage probabilities realistic?"** compares each stage's configured probability with
  the actual win rate of closed deals that reached it. The forecast is only as good as those
  probabilities.

Reports follow the same visibility rules as the record screens, so a rep sees their own numbers
and a manager sees their team's. Every chart has a table view. Dates are UTC and amounts are
summed in one currency, and the page warns if deals use several currencies.

## Production

`docker-compose.prod.yml` runs the stack on one server behind Caddy (automatic HTTPS). The
database, Redis and the API aren't exposed, migrations run as a one-shot step, and the API
refuses to start with unsafe settings. Sign-in is rate-limited, and `deploy/backup.sh` takes
nightly database dumps. See [docs/deployment.md](docs/deployment.md) and
[docs/security.md](docs/security.md).

More detail: [docs/architecture.md](docs/architecture.md).

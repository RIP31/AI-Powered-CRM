# Deploying to a single server

The production setup is `docker-compose.prod.yml`. It runs the same images as local
development on one Linux server, with HTTPS from Caddy. That covers a small team (tens of
users) comfortably. It doesn't cover several servers, zero-downtime deploys or a managed
database. See "Outgrowing one server" at the end.

```
Internet ──443──▶ caddy (TLS, HSTS) ──▶ frontend (nginx: SPA + /api proxy) ──▶ backend (uvicorn ×N)
                                                                              │
                                              worker, beat (Celery) ◀── redis ┤
                                                                              └── db (PostgreSQL)
```

Only Caddy publishes ports (80 and 443). The database, Redis and the API are reachable only
on the private Docker network.

## 1. What you need

- A Linux server with 2 vCPU, 4 GB RAM and 20 GB of disk or more, with Docker Engine and the Compose
  plugin installed.
- A domain name with an A (and/or AAAA) record pointing at the server.
- Ports 80 and 443 open to the internet. Caddy needs port 80 for the Let's Encrypt challenge
  and for redirecting to HTTPS.

## 2. Configure

```bash
git clone https://github.com/RIP31/AI-Powered-CRM.git /opt/ai-powered-crm
cd /opt/ai-powered-crm
cp .env.example .env
chmod 600 .env
```

Edit `.env`:

| Setting | Value |
|---|---|
| `POSTGRES_PASSWORD` | a long random value: `openssl rand -hex 24` |
| `DATABASE_URL` | `postgresql+asyncpg://crm:<that password>@db:5432/crm` |
| `JWT_SECRET` | `openssl rand -hex 32` (changing it later signs everyone out) |
| `CORS_ORIGINS` | empty (`CORS_ORIGINS=`): the app and API share one origin |
| `DOMAIN` | e.g. `crm.example.com` |
| `ACME_EMAIL` | where Let's Encrypt sends certificate expiry warnings |
| `WEB_CONCURRENCY` | API worker processes, about 2 per CPU core |
| `EMAIL_BACKEND`, `SMTP_*`, `EMAIL_FROM` | your provider's SMTP settings (`SMTP_SECURITY=starttls` or `ssl`), see the README |
| `APP_BASE_URL` | optional; defaults to `https://<DOMAIN>`, used for links in emails |
| `LLM_PROVIDER`, `ANTHROPIC_API_KEY`, `XAI_API_KEY`, `GROQ_API_KEY` | optional, see the README |

The stack forces `ENVIRONMENT=production` and `REFRESH_COOKIE_SECURE=true`. In production
the API **refuses to start** if any of these hold:

- the database password is an example value
- `JWT_SECRET` is an example value
- a CORS origin is not `https://`
- `LLM_PROVIDER=anthropic`, `grok` or `groq` is set without its key
- the login rate limits are switched off
- `APP_BASE_URL` is not `https://`
- `EMAIL_BACKEND=smtp` with `SMTP_SECURITY=none`, or with a username and no password

It lists every problem in one error, which you can read with
`docker compose -f docker-compose.prod.yml logs migrate backend`.

## 3. Start

```bash
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
```

Start-up order:

1. `db` and `redis` become healthy.
2. `migrate` runs `alembic upgrade head` once and exits.
3. `backend`, `worker`, `beat`, `frontend` and finally `caddy` start.

Caddy obtains the certificate on the first request, which can take a few seconds.

Then open `https://<DOMAIN>` and create your organization on the sign-up page. To explore
with demo data instead:

```bash
docker compose -f docker-compose.prod.yml exec -e DEMO_PASSWORD='a-long-password' backend python -m app.seed
```

## 4. Update

```bash
cd /opt/ai-powered-crm
deploy/backup.sh                     # always back up before a migration
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

`migrate` runs again before the new API starts. Expect a few seconds of 502s while the
containers restart. This setup doesn't do zero-downtime deploys.

**Rolling back.** Check out the previous commit and run `up -d --build` again. If the update
included a migration, restore the backup you took first. `alembic downgrade` exists for every
migration, but restoring a backup is the safer path for data.

## 5. Backups

`deploy/backup.sh` writes a compressed `pg_dump` to `backups/` and deletes dumps older than
`KEEP_DAYS` (default 14). Schedule it nightly:

```cron
30 2 * * * cd /opt/ai-powered-crm && deploy/backup.sh >> backups/backup.log 2>&1
```

Copy `backups/` off the server too, for example with `rclone` to object storage. A backup on
the same disk doesn't survive losing the disk.

**Restore** into a running stack:

```bash
docker compose -f docker-compose.prod.yml stop backend worker beat
docker compose -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
  < backups/crm-YYYYmmdd-HHMMSS.dump
docker compose -f docker-compose.prod.yml start backend worker beat
```

Test a restore every so often. A backup you have never restored is a hope, not a backup.

Redis holds only job queues and rate-limit counters, so it isn't backed up. If Redis is lost,
pending reminders are re-sent at the next check, and the rate-limit counters start again from zero.

## 6. Operating it

- **Logs:** `docker compose -f docker-compose.prod.yml logs -f backend`. The API logs one JSON
  line per request with a request id. Log files are capped at 5 × 10 MB per container.
- **Health:** `https://<DOMAIN>/health` returns 200 when the database and Redis are reachable,
  and 503 otherwise. Point an uptime monitor at it.
- **Scaling on one box:** raise `WEB_CONCURRENCY` for the API, or the worker's `--concurrency`.
  Never run more than one `beat`, or reminders will be sent twice.
- **Secrets:** they live only in `.env` (mode 600). Don't commit it, and don't bake it into images.

## Outgrowing one server

In rough order, when it becomes necessary:

1. Managed PostgreSQL with point-in-time recovery, which replaces `backup.sh`.
2. Images built in CI and pushed to a registry. The server then pulls them instead of building.
3. More than one API server behind a load balancer. The app is already stateless: sessions are JWTs
   and rate limits are in Redis.
4. Error tracking (e.g. Sentry) and metrics.

Kubernetes isn't on this list on purpose. It's not needed at this size.

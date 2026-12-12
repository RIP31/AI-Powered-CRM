# syntax=docker/dockerfile:1
FROM python:3.13-slim AS builder
RUN pip install --no-cache-dir "uv>=0.5,<1"
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.13-slim
WORKDIR /app
RUN useradd --create-home --uid 1000 app
COPY --from=builder /app/.venv /app/.venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
# WEB_CONCURRENCY sets the number of uvicorn worker processes. FORWARDED_ALLOW_IPS lists
# the proxies whose X-Forwarded-For uvicorn trusts; "*" is safe only because the API port is
# never published in production (only nginx can reach it). See docs/deployment.md.
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 WEB_CONCURRENCY=2 FORWARDED_ALLOW_IPS="*"
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-server-header"]

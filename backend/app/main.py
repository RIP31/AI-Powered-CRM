"""Application factory."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_var
from app.modules import health
from app.modules.accounts.router import router as accounts_router
from app.modules.activities.router import router as activities_router
from app.modules.ai.router import router as ai_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.contacts.router import router as contacts_router
from app.modules.deals.router import pipelines_router
from app.modules.deals.router import router as deals_router
from app.modules.imports.router import router as imports_router
from app.modules.leads.router import router as leads_router
from app.modules.mail.router import router as mail_router
from app.modules.notifications.router import router as notifications_router
from app.modules.reports.router import router as reports_router
from app.modules.scoring.router import router as scoring_router
from app.modules.tasks.router import router as tasks_router
from app.modules.teams.router import router as teams_router
from app.modules.users.router import router as users_router

logger = logging.getLogger("app.request")

# Sent on every response. The API only returns JSON, so its CSP forbids everything; the
# SPA's own CSP is set by nginx (frontend/security-headers.conf). HSTS is added by the
# TLS proxy (deploy/Caddyfile), which is the only part that knows HTTPS is in use.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
API_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    # Responses carry tokens and customer data: never store them in shared or browser caches.
    "Cache-Control": "no-store",
}


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url=None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = request_id
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith(settings.api_prefix):
            for name, value in API_HEADERS.items():
                response.headers.setdefault(name, value)
        logger.info(
            "request",
            extra={
                "extra_fields": {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                }
            },
        )
        return response

    register_exception_handlers(app)
    app.include_router(health.router)
    for router in (
        auth_router,
        users_router,
        teams_router,
        audit_router,
        accounts_router,
        contacts_router,
        leads_router,
        pipelines_router,
        deals_router,
        activities_router,
        tasks_router,
        notifications_router,
        imports_router,
        scoring_router,
        ai_router,
        reports_router,
        mail_router,
    ):
        app.include_router(router, prefix=settings.api_prefix)
    return app


app = create_app()

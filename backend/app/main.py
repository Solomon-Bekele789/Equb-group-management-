"""FastAPI application entrypoint and middleware stack (D02, D03, D07, D09)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.core import router as platform
from app.core.config import APP_NAME, get_settings
from app.core.database import dispose_engine
from app.core.errors import REQUEST_ID_HEADER, register_exception_handlers
from app.core.logging import configure_observability
from app.core.rate_limit import limiter, rate_limit_exceeded_handler
from app.core.request_id import RequestIdMiddleware
from app.modules.admin.router import router as admin
from app.modules.approvals.router import router as approvals
from app.modules.audit import router as audit
from app.modules.auth_users import router as auth_users
from app.modules.closure.router import router as closure
from app.modules.communication.router import router as communication
from app.modules.dashboard import router as dashboard
from app.modules.documents.router import router as documents
from app.modules.expenses.router import router as expenses
from app.modules.governance.router import router as governance
from app.modules.groups import router as groups
from app.modules.ledger.router import router as ledger
from app.modules.memberships import router as memberships
from app.modules.notifications.router import router as notifications
from app.modules.payments.router import router as payments
from app.modules.payouts.router import router as payouts
from app.modules.penalties.router import router as penalties
from app.modules.reports.router import router as reports
from app.modules.rounds import router as rounds
from app.modules.search.router import router as search
from app.modules.sync.router import router as sync

API_PREFIX = "/api/v1"
_MAX_JSON_BODY_BYTES = 1 * 1024 * 1024  # 1 MB per D07 §5
_MAX_UPLOAD_BODY_BYTES = 10 * 1024 * 1024  # 10 MB per D07 §5
_MAINTENANCE_EXEMPT = {
    "/health",
    "/ready",
    f"{API_PREFIX}/health",
    f"{API_PREFIX}/ready",
    f"{API_PREFIX}/app-config",
}


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_observability(settings)

    app = FastAPI(title=f"{APP_NAME} API", version="0.1.0", lifespan=lifespan)
    app.state.limiter = limiter

    @app.middleware("http")
    async def security_and_ops_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        # 1. Maintenance mode gate (D09 §10.5)
        if settings.maintenance_message:
            path = request.url.path
            if path not in _MAINTENANCE_EXEMPT and not path.startswith(f"{API_PREFIX}/admin"):
                return JSONResponse(
                    status_code=503,
                    content={
                        "code": "MAINTENANCE_MODE",
                        "message_key": "errors.common.maintenance",
                        "message": settings.maintenance_message,
                        "details": [],
                        "request_id": request.scope.get("state", {}).get("request_id", "unknown"),
                    },
                )

        # 2. Request size guard (D07 §5)
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                size = int(content_length)
            except ValueError:
                size = 0
            is_upload = request.url.path.endswith("/documents") or request.url.path.endswith(
                "/avatar"
            )
            limit = _MAX_UPLOAD_BODY_BYTES if is_upload else _MAX_JSON_BODY_BYTES
            if size > limit:
                return JSONResponse(
                    status_code=413,
                    content={
                        "code": "FILE_TOO_LARGE" if is_upload else "VALIDATION_ERROR",
                        "message_key": "errors.file.tooLarge"
                        if is_upload
                        else "errors.common.validation",
                        "message": "Request payload is too large.",
                        "details": [],
                        "request_id": request.scope.get("state", {}).get("request_id", "unknown"),
                    },
                )

        response = await call_next(request)

        # 3. Security headers (D07 §5)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if request.url.path.startswith(API_PREFIX):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    app.add_middleware(SlowAPIMiddleware)
    # Middleware added last runs first, so the request id is set before anything else.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "Accept-Language",
            "If-Match",
            REQUEST_ID_HEADER,
        ],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After"],
    )
    app.add_middleware(RequestIdMiddleware)

    register_exception_handlers(app)
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    app.include_router(platform.router, prefix=API_PREFIX)
    app.include_router(auth_users, prefix=API_PREFIX)
    app.include_router(groups, prefix=API_PREFIX)
    app.include_router(memberships, prefix=API_PREFIX)
    app.include_router(audit, prefix=API_PREFIX)
    app.include_router(rounds, prefix=API_PREFIX)
    app.include_router(dashboard, prefix=API_PREFIX)
    app.include_router(documents, prefix=API_PREFIX)
    app.include_router(ledger, prefix=API_PREFIX)
    app.include_router(payments, prefix=API_PREFIX)
    app.include_router(approvals, prefix=API_PREFIX)
    app.include_router(penalties, prefix=API_PREFIX)
    app.include_router(payouts, prefix=API_PREFIX)
    app.include_router(expenses, prefix=API_PREFIX)
    app.include_router(reports, prefix=API_PREFIX)
    app.include_router(communication, prefix=API_PREFIX)
    app.include_router(governance, prefix=API_PREFIX)
    app.include_router(notifications, prefix=API_PREFIX)
    app.include_router(search, prefix=API_PREFIX)
    app.include_router(sync, prefix=API_PREFIX)
    app.include_router(closure, prefix=API_PREFIX)
    app.include_router(admin, prefix=API_PREFIX)

    # Hosting platforms check /health and /ready at the root (D09 §2.1);
    # hidden from the API docs.
    app.add_api_route(
        "/health",
        platform.health,
        response_model=platform.HealthResponse,
        include_in_schema=False,
    )
    app.add_api_route(
        "/ready",
        platform.ready,
        response_model=platform.ReadyResponse,
        include_in_schema=False,
    )
    return app


app = create_app()

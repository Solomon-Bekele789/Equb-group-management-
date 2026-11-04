from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import router as platform
from app.core.config import APP_NAME, get_settings
from app.core.database import dispose_engine
from app.core.errors import REQUEST_ID_HEADER, register_exception_handlers
from app.core.request_id import RequestIdMiddleware
from app.modules.audit import router as audit
from app.modules.auth_users import router as auth_users
from app.modules.dashboard import router as dashboard
from app.modules.documents import router as documents
from app.modules.groups import router as groups
from app.modules.ledger import router as ledger
from app.modules.memberships import router as memberships
from app.modules.payments import router as payments
from app.modules.rounds import router as rounds

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    # Shutdown: close the database connections.
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=f"{APP_NAME} API", version="0.1.0", lifespan=lifespan)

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

    app.include_router(platform.router, prefix=API_PREFIX)
    app.include_router(auth_users, prefix=API_PREFIX)
    app.include_router(groups, prefix=API_PREFIX)
    app.include_router(memberships, prefix=API_PREFIX)
    app.include_router(audit, prefix=API_PREFIX)
    app.include_router(rounds, prefix=API_PREFIX)
    app.include_router(dashboard, prefix=API_PREFIX)
    app.include_router(payments, prefix=API_PREFIX)
    app.include_router(documents, prefix=API_PREFIX)
    app.include_router(ledger, prefix=API_PREFIX)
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

# Pinned Dependency Versions (`D02 §2`)

Confirmed from local lockfiles (`backend/uv.lock`, `frontend/package.json`, `mobile/pubspec.yaml`).

## Backend (`backend/`)
- **Python:** 3.13.17 (`requires-python >= 3.13`)
- **FastAPI:** 0.162.0
- **Uvicorn:** 0.54.0
- **Pydantic / pydantic-settings:** 2.14.1 / 2.16.1
- **SQLAlchemy / asyncpg / Alembic:** 2.1.6 / 0.32.0 / 1.20.1
- **Procrastinate / psycopg:** 3.10.0 / 3.3.6
- **PyJWT / cryptography:** 2.15.1 / 50.0.2
- **orjson / httpx / slowapi / structlog / sentry-sdk:** 3.13.0 / 0.28.1 / 0.1.10 / 26.1.0 / 2.73.0
- **Dev:** pytest 9.1.1, pytest-asyncio 1.4.0, pytest-cov 7.1.0, hypothesis 6.170.9, factory-boy 3.3.3, freezegun 1.5.5, ruff 0.17.2, mypy 2.4.0

## Web (`frontend/`)
- **Node.js:** v26.13.1
- **React / React DOM:** ^19.3.1 (scaffold; TypeScript + TanStack Query + Tailwind + Radix UI + i18next to be installed in Stage 4)
- **Vite:** ^8.3.4

## Mobile (`mobile/`)
- **Dart SDK:** ^3.13.7 (Flutter dependencies Riverpod, go_router, Dio, Drift, SQLCipher, FCM to be pinned in Stage 6)

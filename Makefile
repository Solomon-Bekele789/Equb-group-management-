.PHONY: db-up api-install migrate seed api-dev worker-dev web-dev mobile-run gen test lint

db-up:
	supabase start

api-install:
	cd backend && uv sync

migrate:
	cd backend && uv run alembic upgrade head

seed:
	cd backend && uv run python -m app.seed

api-dev:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

worker-dev:
	cd backend && uv run python -m app.worker

web-dev:
	cd frontend && npm run dev

mobile-run:
	cd mobile && flutter run

gen:
	cd backend && uv run python ../packages/contracts/scripts/export_openapi.py
	cd backend && uv run python ../packages/design-tokens/generate.py
	cd backend && uv run python ../packages/i18n/generate.py

test:
	cd backend && uv run pytest -m "not integration and not concurrency and not performance"

lint:
	cd backend && uv run ruff check . && uv run ruff format --check app tests migrations/env.py && uv run mypy app
	cd backend && uv run python ../packages/i18n/check_i18n.py
	cd backend && uv run python ../packages/contracts/scripts/export_openapi.py --check

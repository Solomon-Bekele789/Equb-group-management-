"""Export or verify OpenAPI 3.1 snapshot from FastAPI app (D02 §8, D08 §5.1)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BACKEND = ROOT / "backend"
OUT_PATH = ROOT / "packages" / "contracts" / "openapi.json"


def _ensure_env() -> None:
    defaults = {
        "ENVIRONMENT": "local",
        "DATABASE_URL": "postgresql+asyncpg://test:test@localhost:5432/equb_test",
        "DATABASE_URL_DIRECT": "postgresql+asyncpg://test:test@localhost:5432/equb_test",
        "SUPABASE_URL": "https://example.supabase.co",
        "SUPABASE_ANON_KEY": "test-anon-key",
        "SUPABASE_SERVICE_ROLE_KEY": "test-service-role-key",
        "SUPABASE_JWKS_URL": "https://example.supabase.co/auth/v1/.well-known/jwks.json",
        "SECRET_KEY": "x" * 64,
        "ALLOWED_ORIGINS": "http://localhost:5173",
        "API_BASE_URL": "http://localhost:8000",
    }
    for key, val in defaults.items():
        os.environ.setdefault(key, val)


def main() -> int:
    _ensure_env()
    sys.path.insert(0, str(BACKEND))
    from app.main import create_app

    app = create_app()
    schema = app.openapi()
    rendered = json.dumps(schema, indent=2, sort_keys=True) + "\n"

    if "--check" in sys.argv:
        if not OUT_PATH.exists():
            print(f"Missing OpenAPI snapshot: {OUT_PATH}", file=sys.stderr)
            return 1
        current = OUT_PATH.read_text(encoding="utf-8")
        if current != rendered:
            print("OpenAPI snapshot is out of date. Run `make gen`.", file=sys.stderr)
            return 1
        print("OpenAPI snapshot matches backend code.")
        return 0

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

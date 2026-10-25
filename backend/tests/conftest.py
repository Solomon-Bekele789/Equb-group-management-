"""Shared test setup.

The environment variables are set here, before any test imports ``app.main``,
so the tests never depend on your real ``.env`` file or touch a real database.
"""

import os

TEST_ENV = {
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
    "MIN_MOBILE_VERSION": "1.0.0",
    "MAINTENANCE_MESSAGE": "",
}

for _name, _value in TEST_ENV.items():
    os.environ[_name] = _value

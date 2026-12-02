"""Application settings read from environment variables (D09 §5.1).

Settings are loaded once and cached. Secrets use ``SecretStr`` so they are
never printed in logs or error messages by accident.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# D01 §3: the app name is a placeholder. Use this constant, never a literal.
APP_NAME = "Equb"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["local", "staging", "production"]
    database_url: str
    database_url_direct: str
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: SecretStr
    supabase_jwks_url: str
    secret_key: SecretStr
    allowed_origins: str
    api_base_url: str

    sentry_dsn_api: str = ""
    fcm_server_key: SecretStr = SecretStr("")
    sms_gateway_url: str = ""
    sms_gateway_api_key: SecretStr = SecretStr("")

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    rate_limit_default: int = Field(default=60, ge=1)
    rate_limit_auth: int = Field(default=10, ge=1)
    file_max_size_mb: int = Field(default=10, ge=1)
    report_worker_concurrency: int = Field(default=2, ge=1)
    min_mobile_version: str = "1.0.0"
    maintenance_message: str = ""

    backup_storage_bucket: str = ""
    backup_encryption_key: SecretStr = SecretStr("")

    @field_validator("secret_key")
    @classmethod
    def _long_secret_key(cls, value: SecretStr) -> SecretStr:
        # D09 §5.1: at least 64 random characters.
        if len(value.get_secret_value()) < 64:
            raise ValueError("SECRET_KEY must be at least 64 characters")
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _no_wildcard_origin(cls, value: str) -> str:
        # D03 B01: CORS allows only the configured web origins.
        if "*" in value:
            raise ValueError("ALLOWED_ORIGINS must list exact origins, not '*'")
        return value

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

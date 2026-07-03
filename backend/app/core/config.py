from __future__ import annotations

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: str = "development"
    log_level: str = "info"

    database_url: str = "postgresql+asyncpg://ledgerly:ledgerly@localhost:5432/ledgerly"

    jwt_secret: str = "dev-only-secret-change-me-0123456789abcdef0123456789abcdef"
    jwt_issuer: str = "ledgerly-api"
    jwt_audience: str = "ledgerly-web"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 7
    refresh_family_ttl_days: int = 30
    refresh_grace_seconds: int = 10

    cookie_secure: bool = False
    cookie_name: str = "refresh_token"
    session_hint_cookie_name: str = "ledgerly_session_hint"

    cors_origins: str = "http://localhost:4200,http://localhost:8080"

    rate_limit_enabled: bool = True
    max_json_body_bytes: int = 1_048_576

    demo_seed: bool = True
    demo_email: str = "demo@ledgerly.app"
    demo_password: str = "DemoPass123!"

    max_upload_mb: int = 5
    max_import_rows: int = 20_000
    swagger_enabled: bool = True

    @model_validator(mode="after")
    def _validate_production_hardening(self) -> Settings:
        if self.environment == "production":
            if self.jwt_secret.startswith("dev-only") or len(self.jwt_secret) < 32:
                raise ValueError(
                    "JWT_SECRET must be a strong, non-development secret in production"
                )
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def access_token_ttl_seconds(self) -> int:
        return self.access_token_ttl_minutes * 60

    @property
    def refresh_token_ttl_seconds(self) -> int:
        return self.refresh_token_ttl_days * 24 * 60 * 60

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_cookie_name(self) -> str:
        if self.cookie_secure and not self.cookie_name.startswith("__Secure-"):
            return f"__Secure-{self.cookie_name}"
        return self.cookie_name

    @property
    def cookie_path(self) -> str:
        return "/api/v1/auth"

    @property
    def allowed_origins(self) -> set[str]:
        return set(self.cors_origins_list)


@lru_cache
def get_settings() -> Settings:
    return Settings()

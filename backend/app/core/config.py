"""Application configuration loaded from environment variables.

Secrets are only ever read from the environment (or a local, git-ignored .env file).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "staging", "production"]

SUPPORTED_LANGUAGES = ("en", "ur", "ar", "es", "fr", "hi", "de")
RTL_LANGUAGES = ("ur", "ar")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Environment = "development"
    app_name: str = "ProofPath AI"
    secret_key: str = Field(default="dev-insecure-secret-change-me", min_length=16)

    database_url: str = "postgresql+psycopg://postgres@localhost:5432/proofpath"
    redis_url: str | None = None

    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = ""  # comma separated, in addition to frontend_url

    # Sessions
    session_ttl_hours: int = 24 * 14
    session_cookie_name: str = "pp_session"
    csrf_cookie_name: str = "pp_csrf"
    cookie_domain: str | None = None

    # Encryption key for third-party tokens (Fernet, urlsafe base64 32 bytes).
    token_encryption_key: str | None = None

    # LLM providers
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    llm_default_provider: str | None = None  # openai | anthropic | gemini
    llm_routing: str | None = None  # JSON override of task routing
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 2
    enable_mock_llm: bool = False  # opt-in, and only honoured in development/test

    # Embeddings
    embedding_provider: str = "hashing"  # hashing | openai | gemini
    embedding_dim: int = 384
    openai_embedding_model: str = "text-embedding-3-small"
    gemini_embedding_model: str = "gemini-embedding-001"

    # Demo mode: enables one-click sign-in to a clearly labelled demo account (POST /api/v1/auth/demo)
    demo_mode: bool = False

    # GitHub OAuth
    github_client_id: str | None = None
    github_client_secret: str | None = None
    github_api_url: str = "https://api.github.com"

    # External career data
    esco_api_url: str = "https://ec.europa.eu/esco/api"
    onet_username: str | None = None
    onet_password: str | None = None

    # Email
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "ProofPath AI <no-reply@proofpath.local>"

    # Sandbox
    sandbox_url: str | None = "http://localhost:8100"
    sandbox_token: str | None = None
    sandbox_timeout_seconds: float = 20.0

    # Uploads
    upload_dir: str = "storage/uploads"
    max_upload_mb: int = 10

    # Rate limits (requests per minute)
    rate_limit_auth: int = 10
    rate_limit_ai: int = 30

    log_level: str = "INFO"

    @field_validator("database_url")
    @classmethod
    def _normalise_db_url(cls, v: str) -> str:
        # Managed providers often hand out postgres:// URLs.
        if v.startswith("postgres://"):
            v = "postgresql+psycopg://" + v[len("postgres://") :]
        elif v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment in ("production", "staging")

    @property
    def mock_llm_allowed(self) -> bool:
        return self.enable_mock_llm and self.environment in ("development", "test")

    @property
    def allowed_origins(self) -> list[str]:
        origins = [self.frontend_url]
        origins += [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_host)

    @property
    def github_configured(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret)

    def validate_for_production(self) -> list[str]:
        problems: list[str] = []
        if self.is_production:
            if self.secret_key.startswith("dev-"):
                problems.append("SECRET_KEY must be set to a strong random value")
            if not self.token_encryption_key:
                problems.append("TOKEN_ENCRYPTION_KEY must be set")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()

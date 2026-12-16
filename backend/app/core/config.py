"""Application configuration.

All runtime configuration comes from environment variables (optionally via a
`.env` file). Values that would be dangerous to guess are validated in
`_validate_for_environment` so a misconfigured production deploy fails fast
instead of running with insecure defaults.
"""

from __future__ import annotations

import json
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent

EnvName = Literal["development", "test", "production"]

# Values shipped in .env.example / docker-compose that must never reach production.
_INSECURE_SECRETS = {"changeme", "secret", "dev-secret-key", "test-secret-key", "insecure"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
        # List settings accept comma-separated strings (CORS_ORIGINS=a,b).
        # Without this, pydantic-settings tries to JSON-decode them first and
        # raises before the CSV validator ever runs.
        enable_decoding=False,
    )

    # --- Application -----------------------------------------------------
    ENV: EnvName = "development"
    APP_NAME: str = "CodePilot AI"
    APP_VERSION: str = "1.0.0"
    API_V1_PREFIX: str = "/api/v1"
    FRONTEND_URL: str = "http://localhost:5173"

    # --- Auth ------------------------------------------------------------
    SECRET_KEY: SecretStr = Field(
        default_factory=lambda: SecretStr(secrets.token_urlsafe(48)),
        description="HMAC signing key for JWTs. Required in production.",
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "codepilot-ai"
    ACCESS_TOKEN_TTL_MINUTES: int = 30
    REFRESH_TOKEN_TTL_DAYS: int = 14
    EMAIL_VERIFICATION_TTL_HOURS: int = 48
    PASSWORD_RESET_TTL_MINUTES: int = 60
    PASSWORD_MIN_LENGTH: int = 10
    # When true, AI endpoints require a verified email address.
    # Secure default: an unverified account must not spend provider tokens.
    # Local flows read the verification link from the console email backend.
    REQUIRE_EMAIL_VERIFICATION: bool = True

    # --- Database --------------------------------------------------------
    DATABASE_URL: str = "postgresql+asyncpg://codepilot:codepilot@localhost:5432/codepilot"
    DB_ECHO: bool = False
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    AUTO_CREATE_TABLES: bool = False  # tests/local bootstrap only; migrations own production

    # --- HTTP ------------------------------------------------------------
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    MAX_REQUEST_BYTES: int = 2_000_000
    TRUSTED_HOSTS: list[str] = ["*"]

    # --- Rate limiting ---------------------------------------------------
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_DEFAULT_PER_MINUTE: int = 120
    RATE_LIMIT_AUTH_PER_MINUTE: int = 10
    RATE_LIMIT_CHAT_PER_MINUTE: int = 20
    RATE_LIMIT_UPLOAD_PER_MINUTE: int = 30

    # --- LLM -------------------------------------------------------------
    LLM_PROVIDER: str = "groq"
    GROQ_API_KEY: SecretStr | None = None
    LLM_DEFAULT_MODEL: str = "llama-3.3-70b-versatile"
    LLM_ALLOWED_MODELS: list[str] = [
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
    ]
    LLM_TEMPERATURE: float = 0.2
    LLM_MAX_OUTPUT_TOKENS: int = 4096
    LLM_REQUEST_TIMEOUT_SECONDS: float = 60.0
    LLM_MAX_RETRIES: int = 2
    LLM_CONTEXT_WINDOW_TOKENS: int = 128_000
    LLM_HISTORY_TOKEN_BUDGET: int = 24_000

    # --- Input limits ----------------------------------------------------
    MAX_MESSAGE_CHARS: int = 24_000
    MAX_UPLOAD_BYTES: int = 1_000_000
    MAX_ATTACHMENTS_PER_MESSAGE: int = 5
    UPLOAD_DIR: Path = BACKEND_DIR / "uploads"
    MAX_CONTEXT_TOKENS: int = 8_000  # project file context injected per request
    MAX_INDEXED_FILES: int = 500

    # --- Sandbox ---------------------------------------------------------
    # Disabled by default: enabling it gives the API permission to talk to the
    # Docker daemon, which is a privileged capability. See docs/SECURITY.md.
    SANDBOX_ENABLED: bool = False
    SANDBOX_DOCKER_SOCKET: str = "/var/run/docker.sock"
    SANDBOX_IMAGE_PYTHON: str = "python:3.12-slim"
    SANDBOX_IMAGE_BASH: str = "debian:12-slim"
    SANDBOX_TIMEOUT_SECONDS: int = 10
    SANDBOX_MEMORY_MB: int = 256
    SANDBOX_CPU_LIMIT: float = 1.0
    SANDBOX_DISK_MB: int = 32
    SANDBOX_PIDS_LIMIT: int = 128
    SANDBOX_MAX_OUTPUT_BYTES: int = 64_000
    SANDBOX_MAX_FILES: int = 16
    SANDBOX_MAX_FILE_BYTES: int = 65_536
    SANDBOX_MAX_PAYLOAD_BYTES: int = 262_144
    SANDBOX_RUNS_PER_MINUTE: int = 10

    # --- Billing ---------------------------------------------------------
    # "disabled" keeps every paid tier unreachable; nothing is charged and the
    # upgrade endpoint returns 503. See docs/BILLING.md before enabling.
    BILLING_PROVIDER: Literal["disabled", "stripe", "manual"] = "disabled"
    STRIPE_SECRET_KEY: SecretStr | None = None
    STRIPE_WEBHOOK_SECRET: SecretStr | None = None
    STRIPE_PRICE_PRO: str | None = None
    STRIPE_PRICE_BUSINESS: str | None = None
    BILLING_CURRENCY: str = "usd"
    BILLING_SUCCESS_URL: str = "http://localhost:8080/billing?status=success"
    BILLING_CANCEL_URL: str = "http://localhost:8080/billing?status=cancelled"
    BILLING_WEBHOOK_TOLERANCE_SECONDS: int = 300

    # --- Email -----------------------------------------------------------
    EMAIL_BACKEND: Literal["console", "smtp"] = "console"
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_FROM: str = "no-reply@codepilot.local"

    # --- Billing (Phase 6) ----------------------------------------------
    BILLING_ENABLED: bool = False
    PAYMENT_PROVIDER: Literal["none", "paystack", "flutterwave"] = "none"
    PAYSTACK_SECRET_KEY: SecretStr | None = None
    PAYSTACK_PUBLIC_KEY: str | None = None
    PAYSTACK_WEBHOOK_SECRET: SecretStr | None = None
    FLUTTERWAVE_SECRET_KEY: SecretStr | None = None
    FLUTTERWAVE_WEBHOOK_HASH: SecretStr | None = None
    BILLING_CURRENCY: str = "KES"

    # --- Observability ---------------------------------------------------
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = True
    SENTRY_DSN: str | None = None

    @field_validator("CORS_ORIGINS", "LLM_ALLOWED_MODELS", "TRUSTED_HOSTS", mode="before")
    @classmethod
    def _split_csv(cls, value: Any) -> Any:
        """Accept both JSON arrays and comma-separated strings from the environment."""
        if isinstance(value, str):
            text = value.strip()
            # JSON arrays are still accepted for compatibility with tooling
            # that emits them; decoding is disabled globally (see model_config).
            if text.startswith("["):
                try:
                    return json.loads(text)
                except ValueError:
                    pass
            return [item.strip() for item in text.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _validate_for_environment(self) -> Settings:
        if self.ENV != "production":
            return self

        problems: list[str] = []

        secret = self.SECRET_KEY.get_secret_value()
        if len(secret) < 32:
            problems.append("SECRET_KEY must be at least 32 characters")
        if secret.lower() in _INSECURE_SECRETS:
            problems.append("SECRET_KEY is a well-known placeholder value")

        if not self.DATABASE_URL.startswith(("postgresql+asyncpg://", "postgresql://")):
            problems.append("DATABASE_URL must point at PostgreSQL in production")
        if "codepilot:codepilot@" in self.DATABASE_URL:
            problems.append("DATABASE_URL still uses the default development credentials")

        if any("localhost" in o or "127.0.0.1" in o for o in self.CORS_ORIGINS):
            problems.append("CORS_ORIGINS still contains localhost entries")
        if "*" in self.CORS_ORIGINS:
            problems.append("CORS_ORIGINS must not be a wildcard when credentials are allowed")
        if self.TRUSTED_HOSTS == ["*"]:
            problems.append("TRUSTED_HOSTS must be explicit in production")

        if self.LLM_PROVIDER == "groq" and not self.GROQ_API_KEY:
            problems.append("GROQ_API_KEY is required when LLM_PROVIDER=groq")
        if not self.RATE_LIMIT_ENABLED:
            problems.append("RATE_LIMIT_ENABLED must stay on in production")
        if self.EMAIL_BACKEND == "smtp" and not self.SMTP_HOST:
            problems.append("SMTP_HOST is required when EMAIL_BACKEND=smtp")

        if problems:
            raise ValueError("Invalid production configuration:\n  - " + "\n  - ".join(problems))
        return self

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"

    @property
    def is_test(self) -> bool:
        return self.ENV == "test"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Test helper: drop the memoised settings so environment changes take effect."""
    get_settings.cache_clear()

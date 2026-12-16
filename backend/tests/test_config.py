"""Configuration validation, especially production safety rails."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _prod(**overrides):
    base = dict(
        ENV="production",
        SECRET_KEY="a" * 48,
        DATABASE_URL="postgresql+asyncpg://u:p@db.internal:5432/codepilot",
        CORS_ORIGINS=["https://app.codepilot.dev"],
        TRUSTED_HOSTS=["api.codepilot.dev"],
        GROQ_API_KEY="gsk_test",
    )
    base.update(overrides)
    return Settings(**base)


def test_production_accepts_a_valid_configuration():
    settings = _prod()
    assert settings.is_production


def test_production_rejects_short_secret():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        _prod(SECRET_KEY="short")


def test_production_rejects_placeholder_secret():
    with pytest.raises(ValidationError, match="placeholder"):
        _prod(SECRET_KEY="changeme")


def test_production_rejects_sqlite():
    with pytest.raises(ValidationError, match="PostgreSQL"):
        _prod(DATABASE_URL="sqlite+aiosqlite:///./dev.db")


def test_production_rejects_default_db_credentials():
    with pytest.raises(ValidationError, match="default development credentials"):
        _prod(DATABASE_URL="postgresql+asyncpg://codepilot:codepilot@db:5432/codepilot")


def test_production_rejects_localhost_cors():
    with pytest.raises(ValidationError, match="localhost"):
        _prod(CORS_ORIGINS=["http://localhost:5173"])


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValidationError, match="wildcard"):
        _prod(CORS_ORIGINS=["*"])


def test_production_requires_llm_key():
    with pytest.raises(ValidationError, match="GROQ_API_KEY"):
        _prod(GROQ_API_KEY=None)


def test_production_requires_rate_limiting():
    with pytest.raises(ValidationError, match="RATE_LIMIT"):
        _prod(RATE_LIMIT_ENABLED=False)


def test_development_is_permissive():
    settings = Settings(ENV="development")
    assert settings.is_production is False
    assert settings.SECRET_KEY.get_secret_value()


def test_cors_accepts_comma_separated_env_value():
    settings = Settings(CORS_ORIGINS="https://a.example,https://b.example")
    assert settings.CORS_ORIGINS == ["https://a.example", "https://b.example"]

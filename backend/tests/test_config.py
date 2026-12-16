"""Configuration parsing and production guardrails."""

from __future__ import annotations

import pytest

from app.core.config import Settings, reset_settings_cache


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in (
        "CORS_ORIGINS",
        "TRUSTED_HOSTS",
        "LLM_ALLOWED_MODELS",
        "ENV",
        "SECRET_KEY",
        "DATABASE_URL",
        "GROQ_API_KEY",
        "RATE_LIMIT_ENABLED",
    ):
        monkeypatch.delenv(name, raising=False)
    reset_settings_cache()
    yield
    reset_settings_cache()


def test_comma_separated_lists_are_accepted(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")
    monkeypatch.setenv("TRUSTED_HOSTS", "a.example,b.example")
    monkeypatch.setenv("LLM_ALLOWED_MODELS", "m-one,m-two")

    settings = Settings(_env_file=None)

    assert settings.CORS_ORIGINS == ["https://a.example", "https://b.example"]
    assert settings.TRUSTED_HOSTS == ["a.example", "b.example"]
    assert settings.LLM_ALLOWED_MODELS == ["m-one", "m-two"]


def test_json_arrays_are_still_accepted(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", '["https://a.example"]')
    settings = Settings(_env_file=None)
    assert settings.CORS_ORIGINS == ["https://a.example"]


def test_single_origin_string(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8080")
    assert Settings(_env_file=None).CORS_ORIGINS == ["http://localhost:8080"]


def test_development_allows_defaults(monkeypatch):
    monkeypatch.setenv("ENV", "development")
    settings = Settings(_env_file=None)
    assert settings.is_production is False


def _production_env(monkeypatch, **overrides):
    values = {
        "ENV": "production",
        "SECRET_KEY": "a" * 48,
        "DATABASE_URL": "postgresql+asyncpg://u:p@db:5432/app",
        "CORS_ORIGINS": "https://codepilot.example",
        "TRUSTED_HOSTS": "codepilot.example",
        "GROQ_API_KEY": "gsk_test",
        "RATE_LIMIT_ENABLED": "true",
    }
    values.update(overrides)
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_valid_production_config_loads(monkeypatch):
    _production_env(monkeypatch)
    settings = Settings(_env_file=None)
    assert settings.is_production is True


def test_production_rejects_short_secret(monkeypatch):
    _production_env(monkeypatch, SECRET_KEY="short")
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None)


def test_production_rejects_placeholder_secret(monkeypatch):
    _production_env(monkeypatch, SECRET_KEY="changeme")
    with pytest.raises(ValueError, match="placeholder"):
        Settings(_env_file=None)


def test_production_rejects_sqlite(monkeypatch):
    _production_env(monkeypatch, DATABASE_URL="sqlite+aiosqlite:///./app.db")
    with pytest.raises(ValueError, match="PostgreSQL"):
        Settings(_env_file=None)


def test_production_rejects_localhost_cors(monkeypatch):
    _production_env(monkeypatch, CORS_ORIGINS="http://localhost:3000")
    with pytest.raises(ValueError, match="localhost"):
        Settings(_env_file=None)


def test_production_rejects_wildcard_hosts(monkeypatch):
    _production_env(monkeypatch, TRUSTED_HOSTS="*")
    with pytest.raises(ValueError, match="TRUSTED_HOSTS"):
        Settings(_env_file=None)


def test_production_requires_api_key(monkeypatch):
    _production_env(monkeypatch, GROQ_API_KEY="")
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        Settings(_env_file=None)


def test_production_requires_rate_limiting(monkeypatch):
    _production_env(monkeypatch, RATE_LIMIT_ENABLED="false")
    with pytest.raises(ValueError, match="RATE_LIMIT_ENABLED"):
        Settings(_env_file=None)

"""
Unit tests for configuration module.

These tests use mocked environment variables — no network or external dependencies.
"""

import os
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from lead_intelligence.config.settings import Settings, get_settings


class TestSettings:
    """Test Settings validation and loading."""

    def test_valid_settings_load(self):
        """Test that valid environment variables load correctly."""
        env_vars = {
            "APP_ENV": "development",
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-serper-key-123",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            settings = Settings()
            assert settings.app_env == "development"
            assert settings.secret_key == "a" * 32
            assert settings.database_url == "postgresql+psycopg://user:pass@localhost:5432/testdb"

    def test_invalid_app_env_raises(self):
        """Test that invalid APP_ENV raises ValidationError."""
        env_vars = {
            "APP_ENV": "invalid",
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValidationError) as exc_info:
                Settings()
            assert "APP_ENV must be one of" in str(exc_info.value)

    def test_default_secret_key_raises(self):
        """Test that default/placeholder secret keys are rejected."""
        env_vars = {
            "SECRET_KEY": "changeme-generate-a-secure-random-key",
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValidationError) as exc_info:
                Settings()
            assert "Secret key must be changed" in str(exc_info.value)

    def test_short_secret_key_raises(self):
        """Test that secret keys shorter than 32 chars are rejected."""
        env_vars = {
            "SECRET_KEY": "short",
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValidationError) as exc_info:
                Settings()
            assert "at least 32 characters" in str(exc_info.value)

    def test_placeholder_serper_key_raises(self):
        """Test that placeholder Serper API key is rejected."""
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "your-serper-api-key-here",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValidationError) as exc_info:
                Settings()
            assert "SERPER_API_KEY must be set to a valid API key" in str(exc_info.value)

    def test_export_dir_created(self, tmp_path):
        """Test that export directory is created if it doesn't exist."""
        export_dir = tmp_path / "custom_exports"
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
            "EXPORT_DIR": str(export_dir),
        }
        with patch.dict(os.environ, env_vars, clear=True):
            settings = Settings()
            assert settings.export_dir == export_dir
            assert export_dir.exists()

    def test_computed_properties(self):
        """Test computed properties."""
        env_vars = {
            "APP_ENV": "development",
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            settings = Settings()
            assert settings.is_development is True
            assert settings.is_production is False

        env_vars["APP_ENV"] = "production"
        with patch.dict(os.environ, env_vars, clear=True):
            # Need to clear cache for new instance
            get_settings.cache_clear()
            settings = Settings()
            assert settings.is_development is False
            assert settings.is_production is True

    def test_log_level_normalization(self):
        """Test that log level is normalized to uppercase."""
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
            "LOG_LEVEL": "debug",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            settings = Settings()
            assert settings.log_level == "DEBUG"

    def test_numeric_validators(self):
        """Test numeric field validators."""
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
            "SERPER_RATE_LIMIT_RPS": "50",
            "SERPER_TIMEOUT_SECONDS": "60",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            settings = Settings()
            assert settings.serper_rate_limit_rps == 50.0
            assert settings.serper_timeout_seconds == 60

    def test_out_of_bounds_numeric_raises(self):
        """Test that out-of-bounds numeric values raise ValidationError."""
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
            "SERPER_RATE_LIMIT_RPS": "200",  # max is 100
        }
        with patch.dict(os.environ, env_vars, clear=True):
            with pytest.raises(ValidationError):
                Settings()


class TestGetSettings:
    """Test get_settings caching behavior."""

    def test_get_settings_returns_cached_instance(self):
        """Test that get_settings returns the same instance on repeated calls."""
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            s1 = get_settings()
            s2 = get_settings()
            assert s1 is s2  # Same object (cached)

    def test_get_settings_cache_clear(self):
        """Test that cache_clear allows new settings to be loaded."""
        env_vars = {
            "SECRET_KEY": "a" * 32,
            "API_SECRET_KEY": "b" * 32,
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost:5432/testdb",
            "SERPER_API_KEY": "valid-key",
            "APP_ENV": "development",
        }
        with patch.dict(os.environ, env_vars, clear=True):
            s1 = get_settings()
            assert s1.app_env == "development"

        # Change env and clear cache
        env_vars["APP_ENV"] = "production"
        with patch.dict(os.environ, env_vars, clear=True):
            get_settings.cache_clear()
            s2 = get_settings()
            assert s2.app_env == "production"
            assert s1 is not s2

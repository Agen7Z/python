"""
Application settings using Pydantic Settings.

All configuration is loaded from environment variables with validation.
Never hardcode secrets or credentials in this file.
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # -------------------------------------------------------------------------
    # Application
    # -------------------------------------------------------------------------
    app_env: str = Field(default="development", alias="APP_ENV")
    app_host: str = Field(default="127.0.0.1", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @field_validator("app_env")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}")
        return v

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v_upper = v.upper()
        if v_upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}")
        return v_upper

    # -------------------------------------------------------------------------
    # Security
    # -------------------------------------------------------------------------
    secret_key: str = Field(alias="SECRET_KEY")
    api_secret_key: str = Field(alias="API_SECRET_KEY")

    @field_validator("secret_key", "api_secret_key")
    @classmethod
    def validate_secret_keys(cls, v: str) -> str:
        if v in {"changeme-generate-a-secure-random-key", "your-secret-key-here", ""}:
            raise ValueError("Secret key must be changed from default value")
        if len(v) < 32:
            raise ValueError("Secret key must be at least 32 characters")
        return v

    # -------------------------------------------------------------------------
    # Database
    # -------------------------------------------------------------------------
    database_url: str = Field(alias="DATABASE_URL")
    db_pool_size: int = Field(default=5, alias="DB_POOL_SIZE", ge=1, le=50)
    db_max_overflow: int = Field(default=10, alias="DB_MAX_OVERFLOW", ge=0, le=50)
    db_pool_timeout: int = Field(default=30, alias="DB_POOL_TIMEOUT", ge=1, le=300)

    # -------------------------------------------------------------------------
    # Serper API
    # -------------------------------------------------------------------------
    serper_api_key: str = Field(alias="SERPER_API_KEY")
    serper_base_url: str = Field(default="https://google.serper.dev", alias="SERPER_BASE_URL")
    serper_timeout_seconds: int = Field(default=30, alias="SERPER_TIMEOUT_SECONDS", ge=5, le=120)
    serper_max_retries: int = Field(default=3, alias="SERPER_MAX_RETRIES", ge=0, le=10)
    serper_rate_limit_rps: float = Field(
        default=10.0, alias="SERPER_RATE_LIMIT_RPS", ge=0.1, le=100
    )
    serper_monthly_budget_usd: float = Field(default=100.0, alias="SERPER_MONTHLY_BUDGET_USD", ge=0)

    @field_validator("serper_api_key")
    @classmethod
    def validate_serper_key(cls, v: str) -> str:
        if v in {"your-serper-api-key-here", "", "changeme"}:
            raise ValueError("SERPER_API_KEY must be set to a valid API key")
        return v

    # -------------------------------------------------------------------------
    # HTTP Client / Scraping
    # -------------------------------------------------------------------------
    http_timeout_connect: float = Field(default=10.0, alias="HTTP_TIMEOUT_CONNECT", ge=1, le=60)
    http_timeout_read: float = Field(default=30.0, alias="HTTP_TIMEOUT_READ", ge=1, le=120)
    http_max_redirects: int = Field(default=5, alias="HTTP_MAX_REDIRECTS", ge=0, le=20)
    http_max_content_size: int = Field(
        default=10_485_760, alias="HTTP_MAX_CONTENT_SIZE", ge=1024, le=100_000_000
    )
    http_user_agent: str = Field(
        default="LeadIntelligence/0.1 (+https://yourcompany.com/bot)", alias="HTTP_USER_AGENT"
    )

    scraper_default_rps: float = Field(default=1.0, alias="SCRAPER_DEFAULT_RPS", ge=0.1, le=50)
    scraper_max_concurrent: int = Field(default=3, alias="SCRAPER_MAX_CONCURRENT", ge=1, le=20)

    # -------------------------------------------------------------------------
    # Export
    # -------------------------------------------------------------------------
    export_dir: Path = Field(default=Path("./exports"), alias="EXPORT_DIR")
    export_max_rows: int = Field(default=100_000, alias="EXPORT_MAX_ROWS", ge=1, le=1_000_000)
    export_filename_template: str = Field(
        default="leads_{country}_{city}_{timestamp}", alias="EXPORT_FILENAME_TEMPLATE"
    )

    @field_validator("export_dir", mode="before")
    @classmethod
    def validate_export_dir(cls, v: str | Path) -> Path:
        path = Path(v) if isinstance(v, str) else v
        path.mkdir(parents=True, exist_ok=True)
        return path

    # -------------------------------------------------------------------------
    # Job Worker
    # -------------------------------------------------------------------------
    worker_poll_interval: int = Field(default=5, alias="WORKER_POLL_INTERVAL", ge=1, le=60)
    worker_heartbeat_interval: int = Field(
        default=30, alias="WORKER_HEARTBEAT_INTERVAL", ge=5, le=300
    )
    worker_job_timeout: int = Field(default=3600, alias="WORKER_JOB_TIMEOUT", ge=60, le=86400)
    worker_max_retries: int = Field(default=3, alias="WORKER_MAX_RETRIES", ge=0, le=10)

    # -------------------------------------------------------------------------
    # Frontend
    # -------------------------------------------------------------------------
    frontend_url: str = Field(default="http://localhost:3000", alias="FRONTEND_URL")

    # -------------------------------------------------------------------------
    # Feature Flags
    # -------------------------------------------------------------------------
    enable_browser_automation: bool = Field(default=False, alias="ENABLE_BROWSER_AUTOMATION")
    enable_api_docs: bool = Field(default=True, alias="ENABLE_API_DOCS")

    # -------------------------------------------------------------------------
    # Computed properties
    # -------------------------------------------------------------------------
    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Uses lru_cache to ensure settings are only parsed once per process.
    Call this function to access settings anywhere in the application.
    """
    return Settings()

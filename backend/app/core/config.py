"""
SuperScout Backend — Application Configuration

All settings are loaded from environment variables.
Never hardcode secrets here.
"""
from functools import lru_cache
import secrets
from typing import List, Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


from pathlib import Path

# Resolve path to .env in superscout root directory
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    In development, values are read from a .env file in the project root.
    In production, set environment variables directly.
    """

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────────────
    APP_NAME: str = "SuperScout API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"  # development | test | production
    DEBUG: bool = False

    # ── Server ─────────────────────────────────────────────────────────────────
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000

    # ── Logging ────────────────────────────────────────────────────────────────
    LOG_LEVEL: str = "INFO"

    # ── CORS ───────────────────────────────────────────────────────────────────
    # Comma-separated list of allowed origins, e.g. "http://localhost:3000"
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    @property
    def allowed_origins_list(self) -> List[str]:
        """Parse the comma-separated ALLOWED_ORIGINS string into a list."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    # ── Security & Authentication ──────────────────────────────────────────────
    SECRET_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_NAME_REFRESH: str = "superscout_refresh"
    COOKIE_NAME_CSRF: str = "superscout_csrf"
    COOKIE_SECURE: Optional[bool] = None
    COOKIE_SAMESITE: Optional[str] = None
    TRUSTED_PROXY_COUNT: int = 1
    RATE_LIMIT_ENABLED: bool = True
    ENABLE_API_DOCS: Optional[bool] = None
    LOGIN_MAX_FAILED_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    ALLOW_PUBLIC_REGISTRATION: bool = False
    ADMIN_BOOTSTRAP_SECRET: str = ""

    # ── Stadium, Weather & Live Cricket Providers ─────────────────────────────
    WEATHER_PROVIDER: str = "open_meteo"  # open_meteo | openweathermap
    OPENWEATHER_API_KEY: str = ""
    WEATHER_CACHE_TTL_SECONDS: int = 600
    LIVE_CRICKET_PROVIDER: str = "manual"  # manual | cricapi
    CRICAPI_KEY: str = ""

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production"

    @property
    def resolved_cookie_secure(self) -> bool:
        if self.COOKIE_SECURE is not None:
            return self.COOKIE_SECURE
        return self.is_production

    @property
    def resolved_cookie_samesite(self) -> str:
        if self.COOKIE_SAMESITE is not None:
            return self.COOKIE_SAMESITE.lower()
        return "none" if self.resolved_cookie_secure else "lax"

    @property
    def resolved_enable_docs(self) -> bool:
        if self.ENABLE_API_DOCS is not None:
            return self.ENABLE_API_DOCS
        return self.DEBUG or not self.is_production

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if self.is_production:
            if not self.SECRET_KEY or len(self.SECRET_KEY.strip()) < 32:
                raise ValueError("SECRET_KEY must be set to at least 32 characters in production.")
            if "*" in self.allowed_origins_list:
                raise ValueError("Wildcard '*' in ALLOWED_ORIGINS is prohibited in production.")
        else:
            if not self.SECRET_KEY:
                # Ephemeral CSPRNG runtime key when running local dev/tests without SECRET_KEY
                self.SECRET_KEY = secrets.token_urlsafe(48)
        return self

    # ── Database ───────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql://superscout:password@localhost:5432/superscout_db"

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith(("postgresql://", "postgresql+psycopg2://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection string")
        return v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """
    Return the cached application settings singleton.

    Using lru_cache ensures settings are only parsed once per process,
    which is important for performance and testability.
    """
    return Settings()

"""All configuration comes from environment variables and is checked once at start-up.

A missing or malformed value stops the server immediately instead of failing later.
"""

from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # NODE_ENV is still accepted so the hosting settings from the first version keep working.
    app_env: Literal["development", "test", "production"] = Field(
        default="development", validation_alias=AliasChoices("APP_ENV", "NODE_ENV")
    )
    database_url: str
    jwt_secret: str = Field(min_length=32)
    app_web_url: str
    # Comma-separated list in the environment, e.g. "https://a.example,https://b.example".
    cors_origins: str = ""
    # Folder with the built web app (apps/mobile/dist). Set in the Docker image; empty locally.
    web_dist_dir: str = ""
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = "HomEvolve <no-reply@homevolve.local>"
    # Browser test suites sign in many times a minute; they may switch the limiter off.
    # Ignored in production no matter what (see rate_limit.py).
    rate_limit_disabled: bool = False
    # Stripe (payments). Test keys (sk_test_…) take test cards only and move no real money.
    # Without a key, development and tests use a stand-in that pays at once; production refuses.
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    # Independent master key for deriving per-controller keys. Empty disables device connections.
    device_master_key: SecretStr = SecretStr("")
    # AI editor for protocols (MEET06). Empty: the button says the editor is not set up.
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-3.6-flash"
    livekit_url: str = ""
    livekit_api_key: SecretStr = SecretStr("")
    livekit_api_secret: SecretStr = SecretStr("")
    # Push notifications (app/push). Web Push: a VAPID key pair (scripts in docs/push.md); empty
    # turns browser push off. Android: the Firebase service account JSON (as is, or base64);
    # empty turns phone push off. Neither is needed for the bell inside the app.
    vapid_public_key: str = ""
    vapid_private_key: SecretStr = SecretStr("")
    vapid_subject: str = "mailto:homevolve.team@gmail.com"
    firebase_service_account: SecretStr = SecretStr("")
    # „Услуги“ (app/providers): Google Places API (New) key. Empty: development and tests show
    # sample firms marked as such; production shows only neighbours' recommendations.
    google_places_api_key: SecretStr = SecretStr("")
    # Most Google searches and most opened firms a day, each (Europe/Sofia day). Keeps the month
    # inside Google's free 1 000 of each; past it „Услуги“ says to try again tomorrow.
    google_places_daily_limit: int = 30

    @field_validator("device_master_key")
    @classmethod
    def valid_device_master_key(cls, value: SecretStr) -> SecretStr:
        if value.get_secret_value() and len(value.get_secret_value()) < 32:
            raise ValueError("DEVICE_MASTER_KEY must contain at least 32 characters")
        return value

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        # Hosting panels give "postgres://" or "postgresql://"; SQLAlchemy needs the driver name.
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # values come from the environment

"""Centralized settings, read from environment variables (see .env.example
at the backend root).

Using pydantic-settings instead of os.environ.get() scattered through the
codebase means every setting is declared once, has a type, and the app
fails fast at startup if something required is missing or the wrong shape
-- rather than crashing later, deep inside a request, with a confusing
error far from the actual cause.
"""
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET_KEY = "dev-only-insecure-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database -- ADR-002: SQLite for dev, Postgres for production.
    # Swapping this one value is what "the same model code targets either
    # database" (ADR-002's whole point) actually looks like in practice.
    database_url: str = "sqlite:///./fulfilliq_dev.db"

    # Claude API -- the Claim Interpreter's only external dependency.
    anthropic_api_key: str = ""

    # The Claude model the Claim Interpreter calls. Haiku 5.5 is the cheapest
    # current model, and this task is narrow structured extraction.
    claude_model: str = "claude-haiku-5-5"

    # Stripe -- ADR-003: test mode, real API calls, fake money.
    stripe_api_key: str = ""

    # Mock Loyalty service -- ADR-004: a separate container, called over
    # real HTTP, not an in-process function.
    loyalty_service_url: str = "http://localhost:8001"

    # Policy Engine defaults. These are only a fallback for local dev
    # before the database has PolicyConfig rows seeded -- the real,
    # tunable-without-a-deploy values live in that table, not here.
    # See data-model.md and ADR-001.
    refund_auto_max_count_90d: int = 6
    refund_auto_max_amount_90d: float = 300.0
    complaint_rate_limit_per_day: int = 10

    # Customer login (app/core/security.py). SECRET_KEY signs session tokens and
    # MUST be replaced with a long random value before any real deployment.
    # COOKIE_SECURE should be true once the site is served over HTTPS (Phase 4).
    secret_key: str = DEV_SECRET_KEY
    session_expire_hours: int = 8
    cookie_secure: bool = False

    # Staff accounts (admin, CS agent) created by app/db/seed.py. The dev default is public,
    # so the server sets its own value. Customer demo logins keep the shared demo password.
    staff_seed_password: str = "demo-password-123"

    # "development" or "production". Production refuses the dev-only defaults above.
    app_env: str = "development"

    @model_validator(mode="after")
    def _refuse_dev_defaults_in_production(self):
        if self.app_env == "production":
            if self.secret_key == DEV_SECRET_KEY:
                raise ValueError("SECRET_KEY must be set to a real value when APP_ENV=production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true when APP_ENV=production")
        return self


settings = Settings()

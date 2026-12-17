"""Tests for production safety checks in app/core/config.py.

The app must refuse to start in production with the dev-only secret key or
with insecure cookies. A wrong value here would silently weaken every login.
"""
import pytest

from app.core.config import DEV_SECRET_KEY, Settings


def test_production_refuses_the_dev_secret_key():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="production", secret_key=DEV_SECRET_KEY, cookie_secure=True)


def test_production_refuses_insecure_cookies():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="production", secret_key="x" * 48, cookie_secure=False)


def test_production_accepts_real_settings():
    settings = Settings(_env_file=None, app_env="production", secret_key="x" * 48, cookie_secure=True)

    assert settings.app_env == "production"


def test_development_keeps_the_dev_defaults_working():
    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.secret_key == DEV_SECRET_KEY

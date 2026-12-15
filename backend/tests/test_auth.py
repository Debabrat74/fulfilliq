"""Tests for customer login (app/api/auth.py, app/core/security.py).

Uses FastAPI's TestClient against an in-memory SQLite database, with the
get_db dependency overridden, the same pattern as test_store_credit_redeem.py.
"""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import ALGORITHM, COOKIE_NAME, hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Customer
from app.models.base import utcnow

PASSWORD = "correct-horse-battery"


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    with Session() as db:
        db.add(Customer(email="jane@example.com", password_hash=hash_password(PASSWORD)))
        db.add(Customer(email="nopassword@example.com", password_hash=None))
        db.commit()

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login(client, email="jane@example.com", password=PASSWORD):
    return client.post("/v1/auth/login", json={"email": email, "password": password})


def test_password_is_stored_as_a_bcrypt_hash_not_plain_text():
    stored = hash_password(PASSWORD)
    assert stored != PASSWORD
    assert stored.startswith("$2")


def test_successful_login_sets_an_http_only_session_cookie(client):
    response = _login(client)

    assert response.status_code == 200
    assert response.json()["email"] == "jane@example.com"
    assert COOKIE_NAME in response.cookies
    assert "httponly" in response.headers["set-cookie"].lower()


def test_wrong_password_is_rejected(client):
    response = _login(client, password="not-the-password")

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_credentials"


def test_unknown_email_gives_the_same_response_as_a_wrong_password(client):
    wrong_password = _login(client, password="not-the-password")
    unknown_email = _login(client, email="nobody@example.com")

    assert unknown_email.status_code == wrong_password.status_code == 401
    assert unknown_email.json() == wrong_password.json()


def test_customer_without_a_password_cannot_log_in(client):
    response = _login(client, email="nopassword@example.com", password=PASSWORD)

    assert response.status_code == 401


def test_me_requires_a_session(client):
    assert client.get("/v1/auth/me").status_code == 401


def test_me_returns_the_logged_in_customer(client):
    _login(client)

    response = client.get("/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "jane@example.com"


def test_logout_ends_the_session(client):
    _login(client)
    client.post("/v1/auth/logout")

    assert client.get("/v1/auth/me").status_code == 401


def test_forged_token_is_rejected(client):
    client.cookies.set(COOKIE_NAME, "not.a.real.token")

    assert client.get("/v1/auth/me").status_code == 401


def test_token_signed_with_another_key_is_rejected(client):
    login = _login(client).json()
    forged = jwt.encode(
        {"sub": login["customer_id"], "exp": utcnow() + timedelta(hours=1)},
        "some-other-key",
        algorithm=ALGORITHM,
    )
    client.cookies.set(COOKIE_NAME, forged)

    assert client.get("/v1/auth/me").status_code == 401


def test_expired_token_is_rejected(client):
    login = _login(client).json()
    expired = jwt.encode(
        {"sub": login["customer_id"], "exp": utcnow() - timedelta(minutes=1)},
        settings.secret_key,
        algorithm=ALGORITHM,
    )
    client.cookies.set(COOKIE_NAME, expired)

    assert client.get("/v1/auth/me").status_code == 401

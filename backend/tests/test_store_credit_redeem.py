"""Tests for POST /v1/store-credit/redeem (app/api/store_credit.py).

Uses FastAPI's TestClient with the get_db dependency overridden to an
in-memory SQLite database (StaticPool keeps the same connection alive
across requests -- the standard pattern for testing FastAPI apps against
SQLite, since a plain :memory: engine would otherwise open a fresh, empty
database on every new connection).
"""
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base, Claim, Complaint, Customer, Order, Resolution
from app.models.base import utcnow
from app.models.remediation import StoreCreditRedemption


@pytest.fixture
def test_session_factory():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)


@pytest.fixture
def client(test_session_factory):
    def override_get_db():
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _seed_redemption(test_session_factory, *, code, expires_in_days=10, already_redeemed=False):
    db = test_session_factory()
    customer = Customer(email="test@example.com")
    db.add(customer)
    db.flush()
    order = Order(order_number="T-1", customer_id=customer.id, channel="BOPIS", status="DELIVERED",
                  total_amount=Decimal("20.00"))
    db.add(order)
    db.flush()
    complaint = Complaint(order_id=order.id, customer_id=customer.id, raw_text="wrong item")
    db.add(complaint)
    db.flush()
    claim = Claim(complaint_id=complaint.id, item_sku="SKU-TEST", issue_type="WRONG_ITEM")
    db.add(claim)
    db.flush()
    resolution = Resolution(
        claim_id=claim.id, remediation_type="STORE_CREDIT", amount=Decimal("3.49"),
        autonomy_tier="AUTO", status="COMPLETED", completed_at=utcnow(),
    )
    db.add(resolution)
    db.flush()
    db.add(StoreCreditRedemption(
        resolution_id=resolution.id, code=code, qr_data="data:image/png;base64,fake",
        expires_at=utcnow() + timedelta(days=expires_in_days),
        redeemed_at=utcnow() if already_redeemed else None,
    ))
    db.commit()
    db.close()


def test_redeem_success(test_session_factory, client):
    _seed_redemption(test_session_factory, code="SC-TEST-0001")

    response = client.post("/v1/store-credit/redeem", json={"code": "SC-TEST-0001"})

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "SC-TEST-0001"
    assert body["status"] == "REDEEMED"
    assert float(body["amount"]) == 3.49
    assert body["redeemed_at"] is not None


def test_redeem_twice_returns_409(test_session_factory, client):
    _seed_redemption(test_session_factory, code="SC-TEST-0002")

    first = client.post("/v1/store-credit/redeem", json={"code": "SC-TEST-0002"})
    second = client.post("/v1/store-credit/redeem", json={"code": "SC-TEST-0002"})

    assert first.status_code == 200
    assert second.status_code == 409


def test_redeem_already_redeemed_returns_409(test_session_factory, client):
    _seed_redemption(test_session_factory, code="SC-TEST-0003", already_redeemed=True)

    response = client.post("/v1/store-credit/redeem", json={"code": "SC-TEST-0003"})

    assert response.status_code == 409


def test_redeem_expired_returns_410(test_session_factory, client):
    _seed_redemption(test_session_factory, code="SC-TEST-0004", expires_in_days=-1)

    response = client.post("/v1/store-credit/redeem", json={"code": "SC-TEST-0004"})

    assert response.status_code == 410


def test_redeem_unknown_code_returns_404(client):
    response = client.post("/v1/store-credit/redeem", json={"code": "SC-NOPE-0000"})

    assert response.status_code == 404

"""Tests for GET /v1/orders/recent (app/api/orders.py).

Same setup as the other API tests: in-memory SQLite, get_db overridden, real
login through /v1/auth/login. No external services are involved.
"""
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Customer, Order
from app.models.base import utcnow

PASSWORD = "correct-horse-battery"


def _seed(Session):
    with Session() as db:
        jane = Customer(email="jane.doe@example.com", password_hash=hash_password(PASSWORD))
        sam = Customer(email="sam.lee@example.com", password_hash=hash_password(PASSWORD))
        db.add_all([jane, sam])
        db.flush()
        jane_new = Order(
            order_number="J-NEW", customer_id=jane.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("54.23"), created_at=utcnow() - timedelta(days=2),
        )
        jane_older = Order(
            order_number="J-OLDER", customer_id=jane.id, channel="SHIP_FROM_DC", status="DELIVERED",
            total_amount=Decimal("12.00"), created_at=utcnow() - timedelta(days=10),
        )
        jane_ancient = Order(
            order_number="J-OLD", customer_id=jane.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("99.00"), created_at=utcnow() - timedelta(days=45),
        )
        sam_new = Order(
            order_number="S-NEW", customer_id=sam.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("7.00"), created_at=utcnow() - timedelta(days=1),
        )
        db.add_all([jane_new, jane_older, jane_ancient, sam_new])
        db.flush()
        ids = {"jane_new": jane_new.id, "jane_older": jane_older.id, "jane_ancient": jane_ancient.id, "sam_new": sam_new.id}
        db.commit()
        return ids


@pytest.fixture
def ctx():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False)
    ids = _seed(Session)

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            client.post("/v1/auth/login", json={"email": "jane.doe@example.com", "password": PASSWORD})
            yield client, ids
    finally:
        app.dependency_overrides.clear()


def test_returns_only_the_customers_orders_from_the_last_30_days(ctx):
    client, ids = ctx

    orders = client.get("/v1/orders/recent").json()["orders"]

    returned_ids = [o["id"] for o in orders]
    assert ids["jane_new"] in returned_ids
    assert ids["jane_older"] in returned_ids
    assert ids["jane_ancient"] not in returned_ids  # 45 days old
    assert ids["sam_new"] not in returned_ids  # someone else's order


def test_orders_are_newest_first(ctx):
    client, ids = ctx

    orders = client.get("/v1/orders/recent").json()["orders"]

    assert [o["id"] for o in orders] == [ids["jane_new"], ids["jane_older"]]


def test_response_has_the_contract_fields_and_amounts(ctx):
    client, _ = ctx

    order = client.get("/v1/orders/recent").json()["orders"][0]

    assert order["order_number"] == "J-NEW"
    assert order["channel"] == "BOPIS"
    assert order["status"] == "DELIVERED"
    assert order["total_amount"] == 54.23
    assert "created_at" in order and "promised_at" in order


def test_another_customer_sees_only_their_own_orders(ctx):
    client, ids = ctx
    client.post("/v1/auth/login", json={"email": "sam.lee@example.com", "password": PASSWORD})

    orders = client.get("/v1/orders/recent").json()["orders"]

    assert [o["id"] for o in orders] == [ids["sam_new"]]


def test_requires_a_login(ctx):
    client, _ = ctx
    client.cookies.clear()

    assert client.get("/v1/orders/recent").status_code == 401

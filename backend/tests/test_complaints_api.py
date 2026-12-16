"""Tests for POST and GET /v1/complaints (app/api/complaints.py).

Claude (get_claude_client) and Stripe (stripe.Refund.create) are replaced
with fakes, so these tests cost nothing and never leave this machine. They
exercise the whole pipeline: login -> ownership -> interpreter -> policy
engine -> executor -> response.
"""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_claude_client
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Complaint, Customer, Item, Order, OrderEvent
from app.models.base import utcnow
from app.services.reply_guard import SAFE_FALLBACK

PASSWORD = "correct-horse-battery"


class FakeMessages:
    def __init__(self):
        self.response = None

    def create(self, **kwargs):
        if self.response is None:
            raise RuntimeError("test did not set a fake Claude response")
        return self.response


def _claims_response(claims):
    tool_use = SimpleNamespace(type="tool_use", name="record_claims", input={"claims": claims})
    return SimpleNamespace(content=[tool_use])


def _seed(Session):
    with Session() as db:
        jane = Customer(email="jane.doe@example.com", password_hash=hash_password(PASSWORD))
        sam = Customer(email="sam.lee@example.com", password_hash=hash_password(PASSWORD))
        db.add_all([jane, sam])
        db.flush()
        jane_order = Order(
            order_number="J-1", customer_id=jane.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("8.98"), stripe_payment_intent_id="pi_test_jane",
        )
        sam_order = Order(
            order_number="S-1", customer_id=sam.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("4.99"), stripe_payment_intent_id="pi_test_sam",
        )
        db.add_all([jane_order, sam_order])
        db.flush()
        eggs = OrderEvent(
            order_id=jane_order.id, event_type="DAMAGED_AT_PICK", item_sku="SKU-EGGS-DOZEN",
            occurred_at=utcnow(), source_system="DC_WMS",
        )
        milk = OrderEvent(
            order_id=jane_order.id, event_type="SUBSTITUTED", item_sku="SKU-MILK-2PCT",
            occurred_at=utcnow(), source_system="BOPIS_PICK_APP",
        )
        db.add_all([
            eggs, milk,
            Item(sku="SKU-EGGS-DOZEN", name="Large Eggs, Dozen", unit_price=Decimal("4.99"), is_perishable=True),
            Item(sku="SKU-MILK-2PCT", name="Whole Milk, 2%", unit_price=Decimal("3.99"), is_perishable=True),
        ])
        db.flush()
        ids = {
            "jane_id": jane.id,
            "jane_order": jane_order.id,
            "sam_order": sam_order.id,
            "eggs_event": eggs.id,
            "milk_event": milk.id,
        }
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

    fake_messages = FakeMessages()
    fake_client = SimpleNamespace(messages=fake_messages)

    def override_get_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_claude_client] = lambda: fake_client
    stripe_patch = patch("stripe.Refund.create", return_value=SimpleNamespace(id="re_test_1"))
    stripe_refund = stripe_patch.start()
    try:
        with TestClient(app) as client:
            client.post("/v1/auth/login", json={"email": "jane.doe@example.com", "password": PASSWORD})
            yield SimpleNamespace(
                client=client, fake=fake_messages, ids=ids, Session=Session, stripe=stripe_refund,
            )
    finally:
        stripe_patch.stop()
        app.dependency_overrides.clear()


def _login_as_sam(client):
    client.post("/v1/auth/login", json={"email": "sam.lee@example.com", "password": PASSWORD})


def _post(client, order_id, raw_text="The eggs arrived smashed."):
    return client.post("/v1/complaints", json={"order_id": order_id, "raw_text": raw_text})


def test_damaged_eggs_are_auto_refunded(ctx):
    ctx.fake.response = _claims_response([{
        "item_sku": "SKU-EGGS-DOZEN", "issue_type": "DAMAGED",
        "matched_event_id": ctx.ids["eggs_event"], "match_confidence": 0.9,
    }])

    response = _post(ctx.client, ctx.ids["jane_order"])

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "AUTO_RESOLVED"
    resolution = body["claims"][0]["resolution"]
    assert resolution["remediation_type"] == "REFUND"
    assert resolution["amount"] == 4.99
    assert resolution["status"] == "COMPLETED"
    assert "refunded $4.99" in body["message"]
    ctx.stripe.assert_called_once()


def test_wrong_item_gets_store_credit_with_a_code(ctx):
    ctx.fake.response = _claims_response([{
        "item_sku": "SKU-MILK-2PCT", "issue_type": "WRONG_ITEM",
        "matched_event_id": ctx.ids["milk_event"], "match_confidence": 0.85,
    }])

    body = _post(ctx.client, ctx.ids["jane_order"]).json()

    resolution = body["claims"][0]["resolution"]
    assert resolution["remediation_type"] == "STORE_CREDIT"
    assert resolution["store_credit"]["code"].startswith("SC-")
    assert resolution["store_credit"]["qr_data"].startswith("data:image/png;base64,")
    assert "store credit" in body["message"]


def test_failed_refund_escalates_instead_of_auto_resolving(ctx):
    ctx.fake.response = _claims_response([{
        "item_sku": "SKU-EGGS-DOZEN", "issue_type": "DAMAGED",
        "matched_event_id": ctx.ids["eggs_event"], "match_confidence": 0.9,
    }])
    ctx.stripe.side_effect = RuntimeError("stripe is down")

    body = _post(ctx.client, ctx.ids["jane_order"]).json()

    assert body["status"] == "ESCALATED"
    assert body["claims"][0]["resolution"]["status"] == "FAILED"
    assert "passed it to our team" in body["message"]


def test_claude_finding_nothing_escalates(ctx):
    ctx.fake.response = _claims_response([])

    body = _post(ctx.client, ctx.ids["jane_order"], raw_text="The cashier was rude.").json()

    assert body["status"] == "ESCALATED"
    assert body["claims"] == []
    assert "passed it to our team" in body["message"]


def test_someone_elses_order_is_refused_with_403(ctx):
    response = _post(ctx.client, ctx.ids["sam_order"])

    assert response.status_code == 403
    assert response.json()["detail"] == "order_not_found_for_customer"


def test_nonexistent_order_is_404(ctx):
    response = _post(ctx.client, "ord_does_not_exist")

    assert response.status_code == 404


def test_empty_complaint_text_is_422(ctx):
    assert _post(ctx.client, ctx.ids["jane_order"], raw_text="").status_code == 422


def test_overlong_complaint_text_is_422(ctx):
    assert _post(ctx.client, ctx.ids["jane_order"], raw_text="x" * 1001).status_code == 422


def test_complaint_requires_a_login(ctx):
    ctx.client.cookies.clear()

    assert _post(ctx.client, ctx.ids["jane_order"]).status_code == 401


def test_daily_complaint_limit_returns_429(ctx):
    with ctx.Session() as db:
        for _ in range(10):  # the default limit is 10 per day
            db.add(Complaint(order_id=ctx.ids["jane_order"], customer_id=ctx.ids["jane_id"], raw_text="old"))
        db.commit()

    response = _post(ctx.client, ctx.ids["jane_order"])

    assert response.status_code == 429


def test_get_returns_the_owners_complaint(ctx):
    ctx.fake.response = _claims_response([])
    created = _post(ctx.client, ctx.ids["jane_order"]).json()

    response = ctx.client.get(f"/v1/complaints/{created['complaint_id']}")

    assert response.status_code == 200
    assert response.json()["complaint_id"] == created["complaint_id"]


def test_get_refuses_another_customers_complaint(ctx):
    ctx.fake.response = _claims_response([])
    created = _post(ctx.client, ctx.ids["jane_order"]).json()
    _login_as_sam(ctx.client)

    response = ctx.client.get(f"/v1/complaints/{created['complaint_id']}")

    assert response.status_code == 403
    assert response.json()["detail"] == "complaint_not_found_for_customer"


def _tool_response(input_):
    return SimpleNamespace(content=[SimpleNamespace(type="tool_use", name="record_claims", input=input_)])


def test_thank_you_gets_a_friendly_reply_and_no_ticket(ctx):
    ctx.fake.response = _tool_response({"message_type": "NOT_A_COMPLAINT", "claims": []})

    body = _post(ctx.client, ctx.ids["jane_order"], raw_text="Thanks, bye!").json()

    assert body["status"] == "NOT_A_COMPLAINT"
    assert body["claims"] == []
    assert "Glad to hear it" in body["message"]


def test_thank_you_does_not_count_toward_the_daily_limit(ctx):
    with ctx.Session() as db:
        for _ in range(10):
            db.add(Complaint(
                order_id=ctx.ids["jane_order"], customer_id=ctx.ids["jane_id"],
                raw_text="thanks", status="NOT_A_COMPLAINT",
            ))
        db.commit()
    ctx.fake.response = _claims_response([{
        "item_sku": "SKU-EGGS-DOZEN", "issue_type": "DAMAGED",
        "matched_event_id": ctx.ids["eggs_event"], "match_confidence": 0.9,
    }])

    response = _post(ctx.client, ctx.ids["jane_order"])

    assert response.status_code == 200
    assert response.json()["status"] == "AUTO_RESOLVED"


def test_safe_claude_reply_is_shown_to_the_customer(ctx):
    ctx.fake.response = _tool_response({
        "message_type": "NOT_A_COMPLAINT", "claims": [],
        "reply": "You're very welcome! Let me know if anything else comes up.",
    })

    body = _post(ctx.client, ctx.ids["jane_order"], raw_text="Thanks!").json()

    assert body["message"] == "You're very welcome! Let me know if anything else comes up."


def test_unsafe_claude_reply_falls_back_to_the_safe_message(ctx):
    ctx.fake.response = _tool_response({
        "message_type": "NOT_A_COMPLAINT", "claims": [],
        "reply": "Someone will look into it and refund $5.",
    })

    body = _post(ctx.client, ctx.ids["jane_order"], raw_text="Thanks!").json()

    assert body["message"] == SAFE_FALLBACK
    assert "Someone" not in body["message"]

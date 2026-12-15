"""Tests for the ops endpoints: agent login, the escalation queue, the detail
view, and approve/reject decisions (app/api/ops.py, app/services/ops_service.py).

Stripe is faked, so refunds cost nothing and never leave this machine.
"""
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Claim, Complaint, Customer, Item, Order, OrderEvent, Resolution
from app.models.base import utcnow
from app.models.remediation import AuditLogEntry, User

PASSWORD = "correct-horse-battery"
AGENT_EMAIL = "agent@example.com"


def _seed(Session):
    with Session() as db:
        jane = Customer(email="jane.doe@example.com", password_hash=hash_password(PASSWORD))
        agent = User(email=AGENT_EMAIL, role="CS_AGENT", auth_ref=hash_password(PASSWORD))
        trust = User(email="ts@example.com", role="TRUST_SAFETY", auth_ref=hash_password(PASSWORD))
        db.add_all([jane, agent, trust])
        db.flush()
        order = Order(
            order_number="J-1", customer_id=jane.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("54.23"), stripe_payment_intent_id="pi_test_jane",
        )
        db.add(order)
        db.flush()
        event = OrderEvent(
            order_id=order.id, event_type="DAMAGED_AT_PICK", item_sku="SKU-EGGS-DOZEN",
            occurred_at=utcnow(), source_system="DC_WMS",
        )
        db.add_all([
            event,
            Item(sku="SKU-EGGS-DOZEN", name="Large Eggs, Dozen", unit_price=Decimal("4.99"), is_perishable=True),
            Item(sku="SKU-MILK-2PCT", name="Whole Milk, 2%", unit_price=Decimal("3.99"), is_perishable=True),
        ])
        db.flush()
        ids = {"jane_id": jane.id, "order_id": order.id, "agent_id": agent.id, "event_id": event.id}
        db.commit()
        return ids


def _escalated_complaint(Session, ids, *, minutes_ago, claims):
    """Creates an ESCALATED complaint with one PENDING_HUMAN_APPROVAL resolution
    per (sku, remediation_type, amount) in `claims`. Returns (complaint_id, resolution_ids)."""
    with Session() as db:
        complaint = Complaint(
            order_id=ids["order_id"], customer_id=ids["jane_id"], raw_text="The eggs were smashed.",
            status="ESCALATED", submitted_at=utcnow() - timedelta(minutes=minutes_ago),
        )
        db.add(complaint)
        db.flush()
        resolution_ids = []
        for sku, remediation_type, amount in claims:
            claim = Claim(
                complaint_id=complaint.id, item_sku=sku, issue_type="DAMAGED",
                matched_event_id=None, match_confidence=0.5, corroborated=False,
            )
            db.add(claim)
            db.flush()
            resolution = Resolution(
                claim_id=claim.id, remediation_type=remediation_type, amount=amount,
                autonomy_tier="HUMAN_GATED", status="PENDING_HUMAN_APPROVAL",
            )
            db.add(resolution)
            db.flush()
            resolution_ids.append(resolution.id)
        db.commit()
        return complaint.id, resolution_ids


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
    stripe_patch = patch("stripe.Refund.create", return_value=SimpleNamespace(id="re_ops_1"))
    stripe_refund = stripe_patch.start()
    try:
        with TestClient(app) as client:
            yield SimpleNamespace(client=client, ids=ids, Session=Session, stripe=stripe_refund)
    finally:
        stripe_patch.stop()
        app.dependency_overrides.clear()


def _login_agent(client, email=AGENT_EMAIL):
    return client.post("/v1/ops/login", json={"email": email, "password": PASSWORD})


def _complaint_status(Session, complaint_id):
    with Session() as db:
        return db.get(Complaint, complaint_id).status


def test_agent_login_with_a_wrong_password_is_401(ctx):
    response = client_post_login(ctx, password="not-the-password")

    assert response.status_code == 401


def client_post_login(ctx, password):
    return ctx.client.post("/v1/ops/login", json={"email": AGENT_EMAIL, "password": password})


def test_queue_lists_escalated_complaints_oldest_first(ctx):
    older, _ = _escalated_complaint(ctx.Session, ctx.ids, minutes_ago=90,
                                    claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    newer, _ = _escalated_complaint(ctx.Session, ctx.ids, minutes_ago=5,
                                    claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    _login_agent(ctx.client)

    queue = ctx.client.get("/v1/ops/queue").json()["queue"]

    assert [item["complaint_id"] for item in queue] == [older, newer]
    assert queue[0]["waiting_minutes"] >= 89
    assert queue[0]["claims"][0]["resolution"]["status"] == "PENDING_HUMAN_APPROVAL"


def test_customers_cannot_reach_the_queue(ctx):
    ctx.client.post("/v1/auth/login", json={"email": "jane.doe@example.com", "password": PASSWORD})

    assert ctx.client.get("/v1/ops/queue").status_code == 401


def test_trust_safety_role_is_refused_with_403(ctx):
    assert _login_agent(ctx.client, email="ts@example.com").status_code == 200

    response = ctx.client.get("/v1/ops/queue")

    assert response.status_code == 403
    assert response.json()["detail"] == "role_not_permitted"


def test_detail_shows_the_order_events_claims_and_audit_trail(ctx):
    complaint_id, _ = _escalated_complaint(ctx.Session, ctx.ids, minutes_ago=10,
                                           claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    with ctx.Session() as db:
        db.add(AuditLogEntry(
            entity_type="Complaint", entity_id=complaint_id, actor_type="POLICY_ENGINE",
            action="ESCALATED", reasoning="Customer at count cap. Routed to human.",
        ))
        db.commit()
    _login_agent(ctx.client)

    detail = ctx.client.get(f"/v1/ops/complaints/{complaint_id}").json()

    assert detail["order"]["events"][0]["event_type"] == "DAMAGED_AT_PICK"
    assert detail["claims"][0]["resolution"]["remediation_type"] == "REFUND"
    assert any(a["action"] == "ESCALATED" and a["actor_type"] == "POLICY_ENGINE" for a in detail["audit_trail"])


def test_approve_refunds_and_closes_a_single_claim_complaint(ctx):
    complaint_id, (resolution_id,) = _escalated_complaint(
        ctx.Session, ctx.ids, minutes_ago=10, claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    _login_agent(ctx.client)

    response = ctx.client.post(f"/v1/ops/resolutions/{resolution_id}/approve", json={"note": "photo confirmed"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "COMPLETED"
    assert body["complaint_status"] == "HUMAN_RESOLVED"
    ctx.stripe.assert_called_once()
    with ctx.Session() as db:
        human_rows = db.scalars(select(AuditLogEntry).where(
            AuditLogEntry.entity_id == resolution_id, AuditLogEntry.actor_type == "HUMAN_USER")).all()
        assert [r.actor_id for r in human_rows] == [ctx.ids["agent_id"]]


def test_reject_requires_a_reason(ctx):
    _, (resolution_id,) = _escalated_complaint(
        ctx.Session, ctx.ids, minutes_ago=10, claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    _login_agent(ctx.client)

    assert ctx.client.post(f"/v1/ops/resolutions/{resolution_id}/reject", json={}).status_code == 422
    assert ctx.client.post(f"/v1/ops/resolutions/{resolution_id}/reject", json={"reason": "no"}).status_code == 422


def test_reject_closes_a_single_claim_complaint_without_moving_money(ctx):
    complaint_id, (resolution_id,) = _escalated_complaint(
        ctx.Session, ctx.ids, minutes_ago=10, claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    _login_agent(ctx.client)

    response = ctx.client.post(
        f"/v1/ops/resolutions/{resolution_id}/reject",
        json={"reason": "order events show the eggs arrived intact"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"
    assert response.json()["complaint_status"] == "HUMAN_RESOLVED"
    ctx.stripe.assert_not_called()


def test_multi_claim_complaint_stays_escalated_until_every_claim_is_decided(ctx):
    complaint_id, (first, second) = _escalated_complaint(
        ctx.Session, ctx.ids, minutes_ago=10,
        claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99")), ("SKU-MILK-2PCT", "LOYALTY_POINTS", Decimal("3.99"))])
    _login_agent(ctx.client)

    after_first = ctx.client.post(f"/v1/ops/resolutions/{first}/approve").json()
    assert after_first["complaint_status"] == "ESCALATED"

    after_second = ctx.client.post(
        f"/v1/ops/resolutions/{second}/reject", json={"reason": "substitution was requested by the customer"}
    ).json()
    assert after_second["complaint_status"] == "HUMAN_RESOLVED"


def test_deciding_twice_returns_409(ctx):
    _, (resolution_id,) = _escalated_complaint(
        ctx.Session, ctx.ids, minutes_ago=10, claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    _login_agent(ctx.client)
    assert ctx.client.post(f"/v1/ops/resolutions/{resolution_id}/approve").status_code == 200

    second = ctx.client.post(f"/v1/ops/resolutions/{resolution_id}/approve")

    assert second.status_code == 409
    assert second.json()["detail"] == "resolution_not_pending"


def test_failed_refund_leaves_the_complaint_escalated(ctx):
    complaint_id, (resolution_id,) = _escalated_complaint(
        ctx.Session, ctx.ids, minutes_ago=10, claims=[("SKU-EGGS-DOZEN", "REFUND", Decimal("4.99"))])
    ctx.stripe.side_effect = RuntimeError("stripe is down")
    _login_agent(ctx.client)

    body = ctx.client.post(f"/v1/ops/resolutions/{resolution_id}/approve").json()

    assert body["status"] == "FAILED"
    assert body["complaint_status"] == "ESCALATED"
    assert _complaint_status(ctx.Session, complaint_id) == "ESCALATED"


def test_unknown_resolution_and_complaint_are_404(ctx):
    _login_agent(ctx.client)

    assert ctx.client.post("/v1/ops/resolutions/res_missing/approve").status_code == 404
    assert ctx.client.get("/v1/ops/complaints/cmp_missing").status_code == 404

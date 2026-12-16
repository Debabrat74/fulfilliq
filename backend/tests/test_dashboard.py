"""Tests for the Trust & Safety dashboard (app/api/dashboard.py, app/services/dashboard_service.py).

The seeded complaints are small and hand-built, so the expected numbers below
can be worked out by hand: see the comments in _seed.
"""
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.models import Base, Claim, Complaint, Customer, Order, Resolution
from app.models.base import utcnow
from app.models.remediation import AuditLogEntry, User

PASSWORD = "correct-horse-battery"
ADMIN_EMAIL = "admin@example.com"
AGENT_EMAIL = "agent@example.com"


def _complaint(db, customer_id, order_id, *, status, submitted_ago_s, resolved_after_s=None):
    submitted = utcnow() - timedelta(seconds=submitted_ago_s)
    resolved = submitted + timedelta(seconds=resolved_after_s) if resolved_after_s is not None else None
    complaint = Complaint(
        order_id=order_id, customer_id=customer_id, raw_text="test", status=status,
        submitted_at=submitted, resolved_at=resolved,
    )
    db.add(complaint)
    db.flush()
    return complaint


def _resolution(db, complaint, *, status, approved_by=None):
    claim = Claim(complaint_id=complaint.id, item_sku="SKU-EGGS-DOZEN", issue_type="DAMAGED", corroborated=True)
    db.add(claim)
    db.flush()
    resolution = Resolution(
        claim_id=claim.id, remediation_type="REFUND", amount=Decimal("4.99"),
        autonomy_tier="AUTO", status=status, approved_by=approved_by,
    )
    db.add(resolution)
    db.flush()
    return resolution


def _seed(Session):
    # Hand-worked expectations:
    #   decided = 2 auto + 1 human + 1 escalated = 4 (the thank-you is not counted)
    #   deflection = 2 / 4 = 0.5
    #   auto times 60s and 120s: median 90, p90 114
    #   human time 1200s: median and p90 1200
    #   auto-approvals = 2 completed resolutions with no human approver (the human one is excluded)
    with Session() as db:
        jane = Customer(email="jane.doe@example.com", password_hash=hash_password(PASSWORD))
        admin = User(email=ADMIN_EMAIL, role="ADMIN", auth_ref=hash_password(PASSWORD))
        agent = User(email=AGENT_EMAIL, role="CS_AGENT", auth_ref=hash_password(PASSWORD))
        db.add_all([jane, admin, agent])
        db.flush()
        order = Order(
            order_number="J-1", customer_id=jane.id, channel="BOPIS", status="DELIVERED",
            total_amount=Decimal("54.23"), stripe_payment_intent_id="pi_test_jane",
        )
        db.add(order)
        db.flush()
        auto_a = _complaint(db, jane.id, order.id, status="AUTO_RESOLVED", submitted_ago_s=600, resolved_after_s=60)
        auto_b = _complaint(db, jane.id, order.id, status="AUTO_RESOLVED", submitted_ago_s=500, resolved_after_s=120)
        human = _complaint(db, jane.id, order.id, status="HUMAN_RESOLVED", submitted_ago_s=3000, resolved_after_s=1200)
        _complaint(db, jane.id, order.id, status="ESCALATED", submitted_ago_s=100)
        _complaint(db, jane.id, order.id, status="NOT_A_COMPLAINT", submitted_ago_s=50)
        res_a = _resolution(db, auto_a, status="COMPLETED")
        res_b = _resolution(db, auto_b, status="COMPLETED")
        res_human = _resolution(db, human, status="COMPLETED", approved_by=admin.id)
        db.commit()
        return {
            "admin_id": admin.id,
            "res_auto_a": res_a.id,
            "res_auto_b": res_b.id,
            "res_human": res_human.id,
        }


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
            yield SimpleNamespace(client=client, ids=ids, Session=Session)
    finally:
        app.dependency_overrides.clear()


def _login(client, email):
    return client.post("/v1/ops/login", json={"email": email, "password": PASSWORD})


def _admin_client(ctx):
    assert _login(ctx.client, ADMIN_EMAIL).status_code == 200
    return ctx.client


def _flag_url(resolution_id):
    return f"/v1/dashboard/resolutions/{resolution_id}/flag"


def test_dashboard_routes_need_a_login(ctx):
    assert ctx.client.get("/v1/dashboard/metrics").status_code == 401
    assert ctx.client.get("/v1/dashboard/audit-log").status_code == 401


def test_cs_agent_is_refused_the_dashboard(ctx):
    with TestClient(app) as agent_client:
        assert _login(agent_client, AGENT_EMAIL).status_code == 200
        assert agent_client.get("/v1/dashboard/metrics").status_code == 403
        assert agent_client.get("/v1/dashboard/audit-log").status_code == 403
        flag = agent_client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "wrong item"})
        assert flag.status_code == 403


def test_metrics_match_the_hand_worked_numbers(ctx):
    client = _admin_client(ctx)

    body = client.get("/v1/dashboard/metrics").json()

    assert body["window_days"] == 30
    assert body["complaints_decided"] == 4
    assert body["deflection_rate"] == 0.5
    assert body["time_to_resolution"]["auto_resolved"] == {"count": 2, "median_seconds": 90, "p90_seconds": 114}
    assert body["time_to_resolution"]["human_resolved"] == {"count": 1, "median_seconds": 1200, "p90_seconds": 1200}
    assert body["false_approval"] == {"auto_approvals_completed": 2, "flagged": 0}
    assert body["false_approval_rate"] == 0.0


def test_flagging_an_auto_approval_moves_the_false_approval_rate(ctx):
    client = _admin_client(ctx)

    response = client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "eggs were fine on arrival"})

    assert response.status_code == 200
    assert response.json() == {"resolution_id": ctx.ids["res_auto_a"], "flagged_false_positive": True}
    body = client.get("/v1/dashboard/metrics").json()
    assert body["false_approval"] == {"auto_approvals_completed": 2, "flagged": 1}
    assert body["false_approval_rate"] == 0.5


def test_flagging_twice_is_refused(ctx):
    client = _admin_client(ctx)
    client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "first flag"})

    second = client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "second flag"})

    assert second.status_code == 409


def test_a_human_approved_resolution_cannot_be_flagged(ctx):
    client = _admin_client(ctx)

    response = client.post(_flag_url(ctx.ids["res_human"]), json={"reason": "a human approved this"})

    assert response.status_code == 409


def test_flagging_an_unknown_resolution_is_404(ctx):
    client = _admin_client(ctx)

    response = client.post(_flag_url("res_does_not_exist"), json={"reason": "no such resolution"})

    assert response.status_code == 404


def test_flag_requires_a_real_reason(ctx):
    client = _admin_client(ctx)

    response = client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "x"})

    assert response.status_code == 422


def test_flag_writes_an_audit_entry_for_the_admin(ctx):
    client = _admin_client(ctx)
    client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "eggs were fine on arrival"})

    with ctx.Session() as db:
        entry = db.scalars(
            select(AuditLogEntry).where(AuditLogEntry.action == "FLAGGED_FALSE_POSITIVE")
        ).one()
    assert entry.entity_type == "Resolution"
    assert entry.entity_id == ctx.ids["res_auto_a"]
    assert entry.actor_type == "HUMAN_USER"
    assert entry.actor_id == ctx.ids["admin_id"]
    assert entry.reasoning == "eggs were fine on arrival"


def test_audit_log_lists_recent_entries_and_filters_by_type_and_date(ctx):
    client = _admin_client(ctx)
    client.post(_flag_url(ctx.ids["res_auto_a"]), json={"reason": "eggs were fine on arrival"})

    everything = client.get("/v1/dashboard/audit-log").json()["entries"]
    resolutions = client.get("/v1/dashboard/audit-log?entity_type=Resolution").json()["entries"]
    complaints = client.get("/v1/dashboard/audit-log?entity_type=Complaint").json()["entries"]
    before_any = client.get("/v1/dashboard/audit-log?to=2000-01-01T00:00:00").json()["entries"]

    assert [e["action"] for e in everything] == ["FLAGGED_FALSE_POSITIVE"]
    assert all(e["entity_type"] == "Resolution" for e in resolutions) and len(resolutions) == 1
    assert complaints == []
    assert before_any == []


def test_dashboard_page_is_served_and_never_inserts_raw_html(ctx):
    with TestClient(app) as client:
        response = client.get("/dashboard")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'id="login-form"' in response.text
    assert "innerHTML" not in response.text
    assert "insertAdjacentHTML" not in response.text

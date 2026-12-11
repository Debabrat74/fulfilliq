"""Tests for the Policy Engine (app/services/policy_engine.py).

Each test runs against a fresh in-memory SQLite database -- never the real
dev database (fulfilliq_dev.db) -- so these can't leave real seed data in
a weird state, and don't need Alembic (Base.metadata.create_all is the
standard shortcut for tests: it builds tables straight from the models,
skipping migration history, which only matters for a real deploy).
"""
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Base, Claim, Complaint, Customer, Item, Order, OrderEvent, PolicyConfig, User
from app.models.base import utcnow
from app.services.policy_engine import evaluate_claim, evaluate_complaint


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _make_order_and_customer(db):
    customer = Customer(email="test@example.com")
    db.add(customer)
    db.flush()
    order = Order(
        order_number="TEST-1", customer_id=customer.id, channel="BOPIS", status="DELIVERED",
        total_amount=Decimal("20.00"),
    )
    db.add(order)
    db.flush()
    return customer, order


def _make_item(db, sku="SKU-TEST", price="4.99"):
    item = Item(sku=sku, name="Test Item", unit_price=Decimal(price), is_perishable=True)
    db.add(item)
    db.flush()
    return item


def _make_claim(db, *, customer, order, sku, issue_type, event_type, raw_text="something went wrong"):
    event = OrderEvent(
        order_id=order.id, event_type=event_type, item_sku=sku,
        occurred_at=utcnow(), source_system="TEST",
    )
    db.add(event)
    db.flush()
    complaint = Complaint(order_id=order.id, customer_id=customer.id, raw_text=raw_text)
    db.add(complaint)
    db.flush()
    claim = Claim(
        complaint_id=complaint.id, item_sku=sku, issue_type=issue_type,
        matched_event_id=event.id, match_confidence=0.9, corroborated=False,
    )
    db.add(claim)
    db.flush()
    return complaint, claim


def test_auto_approved_when_corroborated_and_under_caps(db):
    customer, order = _make_order_and_customer(db)
    _make_item(db, sku="SKU-TEST", price="4.99")
    _complaint, claim = _make_claim(
        db, customer=customer, order=order, sku="SKU-TEST",
        issue_type="DAMAGED", event_type="DAMAGED_AT_PICK",
    )

    resolution = evaluate_claim(db, claim)

    assert resolution is not None
    assert resolution.status == "AUTO_APPROVED"
    assert resolution.remediation_type == "REFUND"
    assert resolution.amount == Decimal("4.99")
    assert claim.corroborated is True


def test_escalates_when_event_type_not_compatible_with_issue_type(db):
    customer, order = _make_order_and_customer(db)
    _make_item(db, sku="SKU-TEST", price="4.99")
    # DELIVERED is not a compatible event_type for a DAMAGED claim.
    _complaint, claim = _make_claim(
        db, customer=customer, order=order, sku="SKU-TEST",
        issue_type="DAMAGED", event_type="DELIVERED",
    )

    resolution = evaluate_claim(db, claim)

    assert resolution is not None
    assert resolution.status == "PENDING_HUMAN_APPROVAL"
    assert claim.corroborated is False


def test_escalates_when_over_count_cap(db):
    customer, order = _make_order_and_customer(db)
    _make_item(db, sku="SKU-TEST", price="4.99")
    admin = User(email="admin@test.com", role="ADMIN", auth_ref="test")
    db.add(admin)
    db.flush()
    db.add(PolicyConfig(key="refund_auto_max_count_90d", value="1", updated_by=admin.id))
    db.add(PolicyConfig(key="refund_auto_max_amount_90d", value="300", updated_by=admin.id))
    db.flush()

    _c1, claim1 = _make_claim(
        db, customer=customer, order=order, sku="SKU-TEST",
        issue_type="DAMAGED", event_type="DAMAGED_AT_PICK", raw_text="damaged 1",
    )
    res1 = evaluate_claim(db, claim1)
    assert res1.status == "AUTO_APPROVED"  # uses up the count-1 cap

    _c2, claim2 = _make_claim(
        db, customer=customer, order=order, sku="SKU-TEST",
        issue_type="DAMAGED", event_type="DAMAGED_AT_PICK", raw_text="damaged 2",
    )
    res2 = evaluate_claim(db, claim2)

    assert res2.status == "PENDING_HUMAN_APPROVAL"


def test_escalates_when_item_not_in_catalog(db):
    customer, order = _make_order_and_customer(db)
    # Deliberately no Item row for this sku.
    _complaint, claim = _make_claim(
        db, customer=customer, order=order, sku="SKU-UNKNOWN",
        issue_type="DAMAGED", event_type="DAMAGED_AT_PICK",
    )

    resolution = evaluate_claim(db, claim)

    assert resolution is None


def test_evaluate_complaint_rolls_up_to_escalated_if_any_claim_needs_human(db):
    customer, order = _make_order_and_customer(db)
    _make_item(db, sku="SKU-A", price="4.99")
    _make_item(db, sku="SKU-B", price="3.49")

    complaint = Complaint(order_id=order.id, customer_id=customer.id, raw_text="two things wrong")
    db.add(complaint)
    db.flush()

    event_good = OrderEvent(order_id=order.id, event_type="DAMAGED_AT_PICK", item_sku="SKU-A",
                             occurred_at=utcnow(), source_system="TEST")
    event_bad = OrderEvent(order_id=order.id, event_type="DELIVERED", item_sku="SKU-B",
                            occurred_at=utcnow(), source_system="TEST")
    db.add_all([event_good, event_bad])
    db.flush()

    claim_good = Claim(complaint_id=complaint.id, item_sku="SKU-A", issue_type="DAMAGED",
                        matched_event_id=event_good.id, match_confidence=0.9, corroborated=False)
    claim_bad = Claim(complaint_id=complaint.id, item_sku="SKU-B", issue_type="DAMAGED",
                       matched_event_id=event_bad.id, match_confidence=0.9, corroborated=False)
    db.add_all([claim_good, claim_bad])
    db.flush()

    evaluate_complaint(db, complaint)

    assert complaint.status == "ESCALATED"
    assert complaint.resolved_by is None


def test_evaluate_complaint_auto_resolves_when_every_claim_auto_approves(db):
    customer, order = _make_order_and_customer(db)
    _make_item(db, sku="SKU-A", price="4.99")

    complaint = Complaint(order_id=order.id, customer_id=customer.id, raw_text="one thing wrong")
    db.add(complaint)
    db.flush()

    event = OrderEvent(order_id=order.id, event_type="DAMAGED_AT_PICK", item_sku="SKU-A",
                        occurred_at=utcnow(), source_system="TEST")
    db.add(event)
    db.flush()

    claim = Claim(complaint_id=complaint.id, item_sku="SKU-A", issue_type="DAMAGED",
                  matched_event_id=event.id, match_confidence=0.9, corroborated=False)
    db.add(claim)
    db.flush()

    evaluate_complaint(db, complaint)

    assert complaint.status == "AUTO_RESOLVED"
    assert complaint.resolved_by == "AGENT"

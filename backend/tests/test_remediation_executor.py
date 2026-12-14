"""Tests for the Remediation Executor (app/services/remediation_executor.py).

Stripe and the Loyalty service calls are mocked here -- these tests check
the executor's own logic (dispatch, row creation, status transitions,
fail-closed behavior), not whether Stripe or the mock Loyalty service
themselves work. The real end-to-end path (actually calling Stripe's
sandbox and a running loyalty_service) is exercised by running
`python -m app.db.seed` for real, not by this file.
"""
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import Base, Claim, Complaint, Customer, Order, Resolution
from app.models.remediation import LoyaltyCreditLog, RefundRequest, StoreCreditRedemption
from app.services.remediation_executor import execute_resolution


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _make_resolution(db, *, remediation_type, loyalty_membership_id="LM-123"):
    customer = Customer(email="test@example.com", loyalty_membership_id=loyalty_membership_id)
    db.add(customer)
    db.flush()
    order = Order(
        order_number="TEST-1", customer_id=customer.id, channel="BOPIS", status="DELIVERED",
        total_amount=Decimal("20.00"), stripe_payment_intent_id="pi_test_123",
    )
    db.add(order)
    db.flush()
    complaint = Complaint(order_id=order.id, customer_id=customer.id, raw_text="something went wrong")
    db.add(complaint)
    db.flush()
    claim = Claim(complaint_id=complaint.id, item_sku="SKU-TEST", issue_type="DAMAGED", corroborated=True)
    db.add(claim)
    db.flush()
    resolution = Resolution(
        claim_id=claim.id, remediation_type=remediation_type, amount=Decimal("4.99"),
        autonomy_tier="AUTO", status="AUTO_APPROVED",
    )
    db.add(resolution)
    db.flush()
    return resolution


def test_execute_refund_success(db):
    resolution = _make_resolution(db, remediation_type="REFUND")

    fake_refund = SimpleNamespace(id="re_fake123")
    with patch("stripe.Refund.create", return_value=fake_refund) as mock_create:
        execute_resolution(db, resolution)

    mock_create.assert_called_once()
    assert mock_create.call_args.kwargs["payment_intent"] == "pi_test_123"
    assert mock_create.call_args.kwargs["amount"] == 499  # $4.99 in cents
    assert mock_create.call_args.kwargs["idempotency_key"] == f"res-{resolution.id}"

    assert resolution.status == "COMPLETED"
    assert resolution.completed_at is not None
    refund_request = db.query(RefundRequest).filter_by(resolution_id=resolution.id).one()
    assert refund_request.status == "CONFIRMED"
    assert refund_request.stripe_refund_id == "re_fake123"


def test_execute_refund_failure_marks_failed(db):
    resolution = _make_resolution(db, remediation_type="REFUND")

    with patch("stripe.Refund.create", side_effect=RuntimeError("card network down")):
        execute_resolution(db, resolution)

    assert resolution.status == "FAILED"
    assert resolution.completed_at is None
    refund_request = db.query(RefundRequest).filter_by(resolution_id=resolution.id).one()
    assert refund_request.status == "FAILED"


def test_execute_loyalty_points_success(db):
    resolution = _make_resolution(db, remediation_type="LOYALTY_POINTS", loyalty_membership_id="LM-999")

    fake_response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"external_confirmation_id": "loy-conf-abc", "status": "CONFIRMED"},
    )
    with patch("httpx.post", return_value=fake_response) as mock_post:
        execute_resolution(db, resolution)

    mock_post.assert_called_once()
    sent_body = mock_post.call_args.kwargs["json"]
    assert sent_body["loyalty_membership_id"] == "LM-999"
    assert sent_body["points"] == 499  # $4.99 * 100 points/dollar

    assert resolution.status == "COMPLETED"
    log = db.query(LoyaltyCreditLog).filter_by(resolution_id=resolution.id).one()
    assert log.external_confirmation_id == "loy-conf-abc"


def test_execute_loyalty_points_without_membership_id_fails_closed(db):
    resolution = _make_resolution(db, remediation_type="LOYALTY_POINTS", loyalty_membership_id=None)

    with patch("httpx.post") as mock_post:
        execute_resolution(db, resolution)

    mock_post.assert_not_called()
    assert resolution.status == "FAILED"


def test_execute_store_credit_generates_code_and_qr(db):
    resolution = _make_resolution(db, remediation_type="STORE_CREDIT")

    execute_resolution(db, resolution)

    assert resolution.status == "COMPLETED"
    redemption = db.query(StoreCreditRedemption).filter_by(resolution_id=resolution.id).one()
    assert redemption.code.startswith("SC-")
    assert redemption.qr_data.startswith("data:image/png;base64,")
    assert redemption.redeemed_at is None


def test_execute_resolution_is_a_noop_if_not_executable(db):
    resolution = _make_resolution(db, remediation_type="REFUND")
    resolution.status = "PENDING_HUMAN_APPROVAL"
    db.flush()

    with patch("stripe.Refund.create") as mock_create:
        execute_resolution(db, resolution)

    mock_create.assert_not_called()
    assert resolution.status == "PENDING_HUMAN_APPROVAL"

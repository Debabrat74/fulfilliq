"""The Remediation Executor -- the only component that actually moves real
money or points. Per threat-model.md's Threat 4, this is architecturally
separate from the Policy Engine on purpose: the Policy Engine only ever
decides AUTO_APPROVED or PENDING_HUMAN_APPROVAL, and this module only
ever executes a Resolution that something else (the Policy Engine, or a
human via the not-yet-built ops-approval endpoint) has already approved.
It never makes an approval decision itself.

Holds the Stripe and Loyalty-service credentials -- the Policy Engine
holds neither. Idempotency keys are derived from the Resolution's own id
(f"res-{resolution.id}") for both Stripe and the Loyalty service, so
re-running execute_resolution on the same resolution never double-charges
or double-credits.
"""
import base64
import secrets
from datetime import timedelta
from io import BytesIO

import httpx
import qrcode
import stripe
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import utcnow
from app.models.catalog import Item  # noqa: F401  (imported for readability of call sites)
from app.models.claim import Claim, Complaint, Resolution
from app.models.order import Customer, Order
from app.models.remediation import AuditLogEntry, LoyaltyCreditLog, RefundRequest, StoreCreditRedemption

stripe.api_key = settings.stripe_api_key

# Named simplification, like ORDERS_RECENT_WINDOW_DAYS in api-contract.md:
# nothing in the PRD or data model defines a dollars-to-points conversion
# rate, so this picks a simple, explicit one (100 points per dollar, a
# common loyalty-program convention) rather than leaving it implicit.
LOYALTY_POINTS_PER_DOLLAR = 100

# Also a named simplification: api-contract.md's store-credit example shows
# a date but never states the window. 90 days matches the system's existing
# 90-day rhythm (the auto-approval caps) rather than introducing a new one.
STORE_CREDIT_EXPIRY_DAYS = 90

EXECUTABLE_STATUSES = {"AUTO_APPROVED", "APPROVED_BY_HUMAN"}


def _log(db: Session, *, complaint: Complaint, resolution: Resolution, action: str, reasoning: str) -> None:
    db.add(
        AuditLogEntry(
            entity_type="Resolution",
            entity_id=resolution.id,
            actor_type="SYSTEM",
            action=action,
            reasoning=reasoning,
            related_customer_id=complaint.customer_id,
            related_order_id=complaint.order_id,
        )
    )


def _execute_refund(db: Session, *, resolution: Resolution, order: Order, complaint: Complaint) -> None:
    idempotency_key = f"res-{resolution.id}"
    try:
        refund = stripe.Refund.create(
            payment_intent=order.stripe_payment_intent_id,
            amount=int(resolution.amount * 100),  # Stripe wants cents
            idempotency_key=idempotency_key,
        )
    except Exception as exc:
        db.add(RefundRequest(
            resolution_id=resolution.id,
            stripe_payment_intent_id=order.stripe_payment_intent_id,
            idempotency_key=idempotency_key,
            status="FAILED",
        ))
        resolution.status = "FAILED"
        _log(db, complaint=complaint, resolution=resolution, action="FAILED",
             reasoning=f"Stripe refund failed: {exc}")
        return

    db.add(RefundRequest(
        resolution_id=resolution.id,
        stripe_payment_intent_id=order.stripe_payment_intent_id,
        stripe_refund_id=refund.id,
        idempotency_key=idempotency_key,
        status="CONFIRMED",
        confirmed_at=utcnow(),
    ))
    resolution.status = "COMPLETED"
    resolution.completed_at = utcnow()
    _log(db, complaint=complaint, resolution=resolution, action="COMPLETED",
         reasoning=f"Stripe refund {refund.id} confirmed for ${resolution.amount:.2f}.")


def _execute_loyalty_points(db: Session, *, resolution: Resolution, customer: Customer, complaint: Complaint) -> None:
    if not customer.loyalty_membership_id:
        # Fails closed, same principle as the Policy Engine: nothing to
        # credit against, so this can't execute -- not a reason to crash
        # or silently skip it.
        resolution.status = "FAILED"
        _log(db, complaint=complaint, resolution=resolution, action="FAILED",
             reasoning="Customer has no loyalty_membership_id -- cannot credit points.")
        return

    idempotency_key = f"res-{resolution.id}"
    points = int(round(resolution.amount * LOYALTY_POINTS_PER_DOLLAR))
    try:
        response = httpx.post(
            f"{settings.loyalty_service_url}/credit",
            json={
                "loyalty_membership_id": customer.loyalty_membership_id,
                "points": points,
                "idempotency_key": idempotency_key,
            },
            timeout=10.0,
        )
        response.raise_for_status()
        confirmation = response.json()
    except Exception as exc:
        db.add(LoyaltyCreditLog(
            resolution_id=resolution.id, points_requested=points,
        ))
        resolution.status = "FAILED"
        _log(db, complaint=complaint, resolution=resolution, action="FAILED",
             reasoning=f"Loyalty service call failed: {exc}")
        return

    db.add(LoyaltyCreditLog(
        resolution_id=resolution.id,
        points_requested=points,
        external_confirmation_id=confirmation["external_confirmation_id"],
        confirmed_at=utcnow(),
    ))
    resolution.status = "COMPLETED"
    resolution.completed_at = utcnow()
    _log(db, complaint=complaint, resolution=resolution, action="COMPLETED",
         reasoning=f"Loyalty service confirmed {points} points ({confirmation['external_confirmation_id']}).")


def _execute_store_credit(db: Session, *, resolution: Resolution, complaint: Complaint) -> None:
    # No external call -- this is generated locally, so there's no failure
    # mode to handle beyond the (astronomically unlikely) chance of a code
    # collision, which this doesn't guard against for V1.
    code = f"SC-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
    qr_image = qrcode.make(code)
    buffer = BytesIO()
    qr_image.save(buffer, format="PNG")
    qr_data = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

    db.add(StoreCreditRedemption(
        resolution_id=resolution.id,
        code=code,
        qr_data=qr_data,
        expires_at=utcnow() + timedelta(days=STORE_CREDIT_EXPIRY_DAYS),
    ))
    resolution.status = "COMPLETED"
    resolution.completed_at = utcnow()
    _log(db, complaint=complaint, resolution=resolution, action="COMPLETED",
         reasoning=f"Store credit code {code} generated, expires in {STORE_CREDIT_EXPIRY_DAYS} days.")


def execute_resolution(db: Session, resolution: Resolution) -> Resolution:
    """Executes an already-approved Resolution for real: a Stripe refund,
    a mock Loyalty Platform credit, or a locally-generated store-credit
    code -- whichever remediation_type applies. Updates the Resolution's
    own status to COMPLETED or FAILED and writes an AuditLogEntry either
    way. Does nothing (returns immediately) if the Resolution isn't in an
    executable state -- most commonly because it's still
    PENDING_HUMAN_APPROVAL, or because it was already executed.
    """
    if resolution.status not in EXECUTABLE_STATUSES:
        return resolution

    claim = db.get(Claim, resolution.claim_id)
    complaint = db.get(Complaint, claim.complaint_id)

    if resolution.remediation_type == "REFUND":
        order = db.get(Order, complaint.order_id)
        _execute_refund(db, resolution=resolution, order=order, complaint=complaint)
    elif resolution.remediation_type == "LOYALTY_POINTS":
        customer = db.get(Customer, complaint.customer_id)
        _execute_loyalty_points(db, resolution=resolution, customer=customer, complaint=complaint)
    elif resolution.remediation_type == "STORE_CREDIT":
        _execute_store_credit(db, resolution=resolution, complaint=complaint)

    db.flush()
    return resolution

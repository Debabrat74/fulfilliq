"""POST /v1/store-credit/redeem -- api-contract.md #15.

A gap found after the fact, not by review: the data model implies a full
redemption lifecycle (StoreCreditRedemption.redeemed_at, starting null),
but nothing ever actually redeemed a code. Real redemption happens by
scanning a QR code at a physical store POS, which this project has no way
to integrate with -- this endpoint is a minimal stand-in for what that POS
integration would call, built for demo completeness (api-contract.md names
this explicitly) rather than left unaddressed.

V1 has no real auth layer at all yet (api-contract.md calls this out as a
named simplification for #14 too) -- a real deployment would gate this
behind an internal/system credential, not leave it open.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.base import ensure_utc, utcnow
from app.models.claim import Claim, Complaint, Resolution
from app.models.remediation import AuditLogEntry, StoreCreditRedemption
from app.schemas.store_credit import RedeemRequest, RedeemResponse

router = APIRouter(prefix="/v1/store-credit", tags=["store-credit"])


@router.post("/redeem", response_model=RedeemResponse)
def redeem_store_credit(request: RedeemRequest, db: Session = Depends(get_db)) -> RedeemResponse:
    redemption = db.query(StoreCreditRedemption).filter_by(code=request.code).one_or_none()
    if redemption is None:
        raise HTTPException(status_code=404, detail="code_not_found")

    if redemption.redeemed_at is not None:
        # The one real guardrail here: a store-credit code is effectively a
        # bearer credential (whoever has it can use it), so without this
        # check the same code could be redeemed twice.
        raise HTTPException(status_code=409, detail="code_already_redeemed")

    if ensure_utc(redemption.expires_at) < utcnow():
        raise HTTPException(status_code=410, detail="code_expired")

    redemption.redeemed_at = utcnow()

    resolution = db.get(Resolution, redemption.resolution_id)
    claim = db.get(Claim, resolution.claim_id)
    complaint = db.get(Complaint, claim.complaint_id)

    db.add(AuditLogEntry(
        entity_type="StoreCreditRedemption",
        entity_id=redemption.id,
        actor_type="SYSTEM",
        action="REDEEMED",
        reasoning=f"Store credit code {redemption.code} redeemed for ${resolution.amount:.2f}.",
        related_customer_id=complaint.customer_id,
        related_order_id=complaint.order_id,
    ))

    db.commit()
    db.refresh(redemption)

    return RedeemResponse(
        code=redemption.code,
        status="REDEEMED",
        amount=resolution.amount,
        redeemed_at=redemption.redeemed_at,
    )

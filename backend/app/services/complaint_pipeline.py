"""Runs one customer complaint through the whole pipeline, in order:

  1. ownership check on the order (403 / 404)
  2. daily complaint limit (429), per threat-model.md Threat 6
  3. Claim Interpreter (Claude) -> Claim rows, or escalate on any failure
  4. Policy Engine -> AUTO_APPROVED or PENDING_HUMAN_APPROVAL per claim
  5. Remediation Executor, only for AUTO_APPROVED resolutions
  6. if any execution failed, escalate the whole complaint to a human

Step 6 closes a gap: evaluate_complaint marks a complaint AUTO_RESOLVED before
money moves, so the result of each execution has to be checked afterward.
"""
from datetime import timedelta

from anthropic import Anthropic
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import utcnow
from app.models.catalog import Item
from app.models.claim import Claim, Complaint
from app.models.order import Customer, Order
from app.models.remediation import AuditLogEntry, PolicyConfig, StoreCreditRedemption
from app.schemas.complaints import ClaimOut, ComplaintResponse, ResolutionOut, StoreCreditOut
from app.services.claim_interpreter import interpret_complaint
from app.services.customer_message import NOT_A_COMPLAINT_MESSAGE, RemediationSummary, build_customer_message
from app.services.policy_engine import evaluate_complaint
from app.services.remediation_executor import execute_resolution


class ComplaintError(Exception):
    """A rejection the API should return to the caller as an HTTP error."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _daily_complaint_limit(db: Session) -> int:
    row = db.scalar(select(PolicyConfig).where(PolicyConfig.key == "complaint_rate_limit_per_day"))
    return int(row.value) if row is not None else settings.complaint_rate_limit_per_day


def _complaints_in_last_day(db: Session, customer_id: str) -> int:
    cutoff = utcnow() - timedelta(hours=24)
    return db.scalar(
        select(func.count(Complaint.id)).where(
            Complaint.customer_id == customer_id,
            Complaint.submitted_at >= cutoff,
            Complaint.status != "NOT_A_COMPLAINT",
        )
    ) or 0


def _execute_approved(db: Session, complaint: Complaint) -> None:
    for claim in complaint.claims:
        if claim.resolution is not None and claim.resolution.status == "AUTO_APPROVED":
            execute_resolution(db, claim.resolution)

    failed = [c for c in complaint.claims if c.resolution is not None and c.resolution.status == "FAILED"]
    if failed:
        # Money didn't fully move, so the complaint can't stay AUTO_RESOLVED.
        complaint.status = "ESCALATED"
        complaint.resolved_by = None
        complaint.resolved_at = None
        db.add(
            AuditLogEntry(
                entity_type="Complaint", entity_id=complaint.id, actor_type="SYSTEM",
                action="ESCALATED",
                reasoning=f"{len(failed)} remediation(s) failed to execute; routed to a human.",
                related_customer_id=complaint.customer_id, related_order_id=complaint.order_id,
            )
        )
    db.flush()


def submit_complaint(
    db: Session, customer: Customer, order_id: str, raw_text: str, client: Anthropic | None = None,
) -> Complaint:
    order = db.get(Order, order_id)
    if order is None:
        raise ComplaintError(404, "order_not_found")
    if order.customer_id != customer.id:
        # Same error whether the order is someone else's or missing elsewhere:
        # never confirm that an order ID exists for another customer.
        raise ComplaintError(403, "order_not_found_for_customer")
    if _complaints_in_last_day(db, customer.id) >= _daily_complaint_limit(db):
        raise ComplaintError(429, "complaint_rate_limit_exceeded")

    complaint = Complaint(order_id=order.id, customer_id=customer.id, raw_text=raw_text)
    db.add(complaint)
    db.flush()

    claims = interpret_complaint(db, complaint, client=client)
    if claims:  # on any interpreter failure it has already escalated and returned []
        db.flush()
        db.refresh(complaint)
        evaluate_complaint(db, complaint)
        if complaint.status == "AUTO_RESOLVED":
            _execute_approved(db, complaint)

    db.commit()
    db.refresh(complaint)
    return complaint


def _customer_message_for(db: Session, complaint: Complaint, summaries: list[RemediationSummary]) -> str:
    if complaint.status == "NOT_A_COMPLAINT":
        row = db.scalar(
            select(AuditLogEntry)
            .where(AuditLogEntry.entity_id == complaint.id, AuditLogEntry.action == "NOT_A_COMPLAINT")
            .order_by(AuditLogEntry.occurred_at.desc())
        )
        stored = (row.after_state or {}).get("customer_reply") if row is not None else None
        return stored or NOT_A_COMPLAINT_MESSAGE
    return build_customer_message(complaint.status, summaries)


def build_complaint_response(db: Session, complaint: Complaint) -> ComplaintResponse:
    claims_out: list[ClaimOut] = []
    summaries: list[RemediationSummary] = []
    for claim in complaint.claims:
        item = db.scalar(select(Item).where(Item.sku == claim.item_sku))
        item_name = item.name if item is not None else claim.item_sku
        resolution_out = None
        resolution = claim.resolution
        if resolution is not None:
            store_credit_out = None
            redemption = db.scalar(
                select(StoreCreditRedemption).where(StoreCreditRedemption.resolution_id == resolution.id)
            )
            if redemption is not None:
                store_credit_out = StoreCreditOut(
                    code=redemption.code, qr_data=redemption.qr_data, expires_at=redemption.expires_at,
                )
                summaries.append(RemediationSummary(
                    item_name=item_name, remediation_type=resolution.remediation_type,
                    amount=resolution.amount, store_credit_code=redemption.code,
                    store_credit_expires=redemption.expires_at,
                ))
            else:
                summaries.append(RemediationSummary(
                    item_name=item_name, remediation_type=resolution.remediation_type,
                    amount=resolution.amount,
                ))
            resolution_out = ResolutionOut(
                remediation_type=resolution.remediation_type,
                amount=float(resolution.amount),
                status=resolution.status,
                store_credit=store_credit_out,
            )
        claims_out.append(ClaimOut(
            claim_id=claim.id, issue_type=claim.issue_type,
            corroborated=claim.corroborated, resolution=resolution_out,
        ))
    return ComplaintResponse(
        complaint_id=complaint.id,
        status=complaint.status,
        claims=claims_out,
        message=_customer_message_for(db, complaint, summaries),
    )

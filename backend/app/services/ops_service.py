"""Human review of escalated complaints: the queue, the detail view, and the
approve and reject decisions (api-contract.md, sections 4-6).

A decision is applied with a conditional UPDATE: it only succeeds if the
resolution is still PENDING_HUMAN_APPROVAL. If two agents act at the same
moment, one wins and the other gets a 409. The complaint only becomes
HUMAN_RESOLVED once every claim has a finished decision (COMPLETED or
REJECTED). Until then it stays ESCALATED.
"""
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.base import ensure_utc, utcnow
from app.models.claim import Claim, Complaint, Resolution
from app.models.order import Order, OrderEvent
from app.models.remediation import AuditLogEntry, User
from app.schemas.ops import (
    AuditEntry,
    ClaimDetail,
    ComplaintDetail,
    EventDetail,
    OrderDetail,
    QueueItem,
    QueueResponse,
    ResolutionDecisionResponse,
    ResolutionDetail,
)
from app.services.remediation_executor import execute_resolution

PENDING = "PENDING_HUMAN_APPROVAL"
DECIDED_STATUSES = ("COMPLETED", "REJECTED")


class OpsError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _claim_detail(claim: Claim) -> ClaimDetail:
    resolution = claim.resolution
    resolution_out = None
    if resolution is not None:
        resolution_out = ResolutionDetail(
            resolution_id=resolution.id,
            remediation_type=resolution.remediation_type,
            amount=float(resolution.amount),
            status=resolution.status,
        )
    return ClaimDetail(
        claim_id=claim.id,
        issue_type=claim.issue_type,
        matched_event_id=claim.matched_event_id,
        match_confidence=claim.match_confidence,
        corroborated=claim.corroborated,
        resolution=resolution_out,
    )


def list_queue(db: Session) -> QueueResponse:
    complaints = db.scalars(
        select(Complaint).where(Complaint.status == "ESCALATED").order_by(Complaint.submitted_at.asc())
    ).all()
    now = utcnow()
    items = []
    for complaint in complaints:
        order = db.get(Order, complaint.order_id)
        waiting_minutes = int((now - ensure_utc(complaint.submitted_at)).total_seconds() // 60)
        items.append(QueueItem(
            complaint_id=complaint.id,
            order_number=order.order_number if order is not None else "",
            submitted_at=complaint.submitted_at,
            waiting_minutes=waiting_minutes,
            claims=[_claim_detail(c) for c in complaint.claims],
        ))
    return QueueResponse(queue=items)


def complaint_detail(db: Session, complaint_id: str) -> ComplaintDetail:
    complaint = db.get(Complaint, complaint_id)
    if complaint is None:
        raise OpsError(404, "complaint_not_found")
    order = db.get(Order, complaint.order_id)
    events = db.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.occurred_at)
    ).all()
    entity_ids = {complaint.id}
    entity_ids.update(c.id for c in complaint.claims)
    entity_ids.update(c.resolution.id for c in complaint.claims if c.resolution is not None)
    audit_rows = db.scalars(
        select(AuditLogEntry).where(AuditLogEntry.entity_id.in_(list(entity_ids)))
        .order_by(AuditLogEntry.occurred_at.asc())
    ).all()
    return ComplaintDetail(
        complaint_id=complaint.id,
        raw_text=complaint.raw_text,
        status=complaint.status,
        submitted_at=complaint.submitted_at,
        order=OrderDetail(
            id=order.id,
            order_number=order.order_number,
            channel=order.channel,
            promised_at=order.promised_at,
            total_amount=float(order.total_amount),
            events=[
                EventDetail(event_type=e.event_type, item_sku=e.item_sku, occurred_at=e.occurred_at)
                for e in events
            ],
        ),
        claims=[_claim_detail(c) for c in complaint.claims],
        audit_trail=[
            AuditEntry(action=a.action, actor_type=a.actor_type, reasoning=a.reasoning, occurred_at=a.occurred_at)
            for a in audit_rows
        ],
    )


def _close_if_fully_decided(db: Session, complaint: Complaint) -> None:
    claims = complaint.claims
    if claims and all(
        c.resolution is not None and c.resolution.status in DECIDED_STATUSES for c in claims
    ):
        complaint.status = "HUMAN_RESOLVED"
        complaint.resolved_by = "HUMAN"
        complaint.resolved_at = utcnow()
    db.flush()


def decide_resolution(
    db: Session, agent: User, resolution_id: str, *, approve: bool, reasoning: str,
) -> ResolutionDecisionResponse:
    resolution = db.get(Resolution, resolution_id)
    if resolution is None:
        raise OpsError(404, "resolution_not_found")

    values = {"status": "APPROVED_BY_HUMAN" if approve else "REJECTED"}
    if approve:
        values["approved_by"] = agent.id
    result = db.execute(
        update(Resolution)
        .where(Resolution.id == resolution_id, Resolution.status == PENDING)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise OpsError(409, "resolution_not_pending")
    db.refresh(resolution)

    claim = db.get(Claim, resolution.claim_id)
    complaint = db.get(Complaint, claim.complaint_id)
    db.add(AuditLogEntry(
        entity_type="Resolution", entity_id=resolution.id, actor_type="HUMAN_USER",
        actor_id=agent.id, action=values["status"], reasoning=reasoning,
        related_customer_id=complaint.customer_id, related_order_id=complaint.order_id,
    ))
    db.flush()

    if approve:
        # The same executor the automatic path uses: a real Stripe or Loyalty call.
        execute_resolution(db, resolution)

    _close_if_fully_decided(db, complaint)
    db.commit()
    db.refresh(resolution)
    db.refresh(complaint)
    return ResolutionDecisionResponse(
        resolution_id=resolution.id,
        status=resolution.status,
        complaint_status=complaint.status,
    )

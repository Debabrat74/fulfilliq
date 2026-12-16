"""Trust & Safety dashboard logic (api-contract.md, chunk 3).

Metrics are computed on read from the existing tables, so there is no second
copy of the numbers to fall out of sync. A rate returns None when there is
nothing to divide by, rather than a misleading 0%.
"""
from datetime import datetime, timedelta
from statistics import median, quantiles

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.base import ensure_utc, utcnow
from app.models.claim import Claim, Complaint, Resolution
from app.models.remediation import AuditLogEntry, User

DECIDED_STATUSES = ("AUTO_RESOLVED", "ESCALATED", "HUMAN_RESOLVED")


class DashboardError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _rate(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def _timing(seconds: list[float]) -> dict:
    if not seconds:
        return {"count": 0, "median_seconds": None, "p90_seconds": None}
    p90 = quantiles(seconds, n=10, method="inclusive")[8] if len(seconds) > 1 else seconds[0]
    return {"count": len(seconds), "median_seconds": round(median(seconds)), "p90_seconds": round(p90)}


def metrics(db: Session, window_days: int) -> dict:
    since = utcnow() - timedelta(days=window_days)
    complaints = db.scalars(select(Complaint).where(Complaint.submitted_at >= since)).all()

    counts = {status: 0 for status in DECIDED_STATUSES}
    auto_seconds: list[float] = []
    human_seconds: list[float] = []
    for complaint in complaints:
        if complaint.status in counts:
            counts[complaint.status] += 1
        if complaint.resolved_at is None:
            continue
        seconds = (ensure_utc(complaint.resolved_at) - ensure_utc(complaint.submitted_at)).total_seconds()
        if complaint.status == "AUTO_RESOLVED":
            auto_seconds.append(seconds)
        elif complaint.status == "HUMAN_RESOLVED":
            human_seconds.append(seconds)

    # Auto-approvals are the completed resolutions with no human approver.
    auto_approvals = db.scalars(
        select(Resolution).where(
            Resolution.status == "COMPLETED",
            Resolution.approved_by.is_(None),
            Resolution.created_at >= since,
        )
    ).all()
    flagged = sum(1 for resolution in auto_approvals if resolution.flagged_false_positive)

    decided = sum(counts.values())
    return {
        "window_days": window_days,
        "complaints_decided": decided,
        "deflection_rate": _rate(counts["AUTO_RESOLVED"], decided),
        "time_to_resolution": {
            "auto_resolved": _timing(auto_seconds),
            "human_resolved": _timing(human_seconds),
        },
        "false_approval_rate": _rate(flagged, len(auto_approvals)),
        "false_approval": {"auto_approvals_completed": len(auto_approvals), "flagged": flagged},
    }


def audit_log(
    db: Session,
    *,
    entity_type: str | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
    limit: int = 100,
) -> dict:
    query = select(AuditLogEntry).order_by(AuditLogEntry.occurred_at.desc()).limit(limit)
    if entity_type:
        query = query.where(AuditLogEntry.entity_type == entity_type)
    if from_:
        query = query.where(AuditLogEntry.occurred_at >= from_)
    if to:
        query = query.where(AuditLogEntry.occurred_at <= to)
    entries = db.scalars(query).all()
    return {
        "entries": [
            {
                "id": entry.id,
                "entity_type": entry.entity_type,
                "entity_id": entry.entity_id,
                "actor_type": entry.actor_type,
                "action": entry.action,
                "reasoning": entry.reasoning,
                "occurred_at": ensure_utc(entry.occurred_at).isoformat(),
            }
            for entry in entries
        ]
    }


def flag_resolution(db: Session, admin: User, resolution_id: str, reason: str) -> dict:
    """Marks a completed auto-approval as a false positive, after the fact.
    The conditional UPDATE means a double click can flag it only once."""
    resolution = db.get(Resolution, resolution_id)
    if resolution is None:
        raise DashboardError(404, "resolution_not_found")

    result = db.execute(
        update(Resolution)
        .where(
            Resolution.id == resolution_id,
            Resolution.status == "COMPLETED",
            Resolution.approved_by.is_(None),
            Resolution.flagged_false_positive.is_(False),
        )
        .values(flagged_false_positive=True, flagged_by=admin.id)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        raise DashboardError(409, "resolution_not_flaggable")
    db.refresh(resolution)

    claim = db.get(Claim, resolution.claim_id)
    complaint = db.get(Complaint, claim.complaint_id)
    db.add(AuditLogEntry(
        entity_type="Resolution", entity_id=resolution.id, actor_type="HUMAN_USER",
        actor_id=admin.id, action="FLAGGED_FALSE_POSITIVE", reasoning=reason,
        related_customer_id=complaint.customer_id, related_order_id=complaint.order_id,
    ))
    db.commit()
    return {"resolution_id": resolution.id, "flagged_false_positive": True}

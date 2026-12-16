"""Chunk 2 of the data model -- complaint, claim, and resolution.

Mirrors docs/02-architecture/data-model.md and erd-chunk2.mmd exactly:
Complaint --(decomposes into)--> Claim --(resolves to)--> Resolution.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, generate_id, utcnow


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("cmp"))
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    # Denormalized -- reachable via Order too, but kept directly here so the
    # 90-day frequency query (Policy Engine) doesn't need a join every time.
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"))
    raw_text: Mapped[str]
    submitted_at: Mapped[datetime] = mapped_column(default=utcnow)  # start the clock
    # PENDING / AUTO_RESOLVED / ESCALATED / HUMAN_RESOLVED / NOT_A_COMPLAINT
    status: Mapped[str] = mapped_column(default="PENDING")
    resolved_by: Mapped[str | None] = mapped_column(default=None)  # AGENT / HUMAN
    resolved_at: Mapped[datetime | None] = mapped_column(default=None)  # stop the clock

    claims: Mapped[list["Claim"]] = relationship(back_populates="complaint")


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("clm"))
    complaint_id: Mapped[str] = mapped_column(ForeignKey("complaints.id"))
    item_sku: Mapped[str]
    # DAMAGED / SPOILED / WRONG_ITEM / MISSING_ITEM / BAD_SUBSTITUTION / DUPLICATE
    issue_type: Mapped[str]
    matched_event_id: Mapped[str | None] = mapped_column(ForeignKey("order_events.id"), default=None)
    match_confidence: Mapped[float | None] = mapped_column(default=None)  # from Claim Interpreter
    corroborated: Mapped[bool] = mapped_column(default=False)  # Policy Engine's deterministic yes/no

    complaint: Mapped["Complaint"] = relationship(back_populates="claims")
    resolution: Mapped["Resolution | None"] = relationship(back_populates="claim", uselist=False)


class Resolution(Base):
    __tablename__ = "resolutions"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("res"))
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), unique=True)
    remediation_type: Mapped[str]  # LOYALTY_POINTS / STORE_CREDIT / REFUND
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # see order.py's note on precision
    autonomy_tier: Mapped[str]  # AUTO / CAPPED_AUTO / HUMAN_GATED
    # AUTO_APPROVED / PENDING_HUMAN_APPROVAL / APPROVED_BY_HUMAN / REJECTED / COMPLETED / FAILED
    status: Mapped[str]
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), default=None)
    flagged_false_positive: Mapped[bool] = mapped_column(default=False)  # set during Trust & Safety audit
    flagged_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(default=None)  # actual stop-the-clock timestamp

    claim: Mapped["Claim"] = relationship(back_populates="resolution")

"""Chunk 3 of the data model -- remediation detail, audit, config, and users.

Mirrors docs/02-architecture/data-model.md and erd-chunk3.mmd exactly.
StoreCreditRedemption, RefundRequest, and LoyaltyCreditLog each reference
Resolution.id, but only one of the three ever gets a row per resolution --
whichever matches that resolution's remediation_type.
"""
from datetime import datetime

from sqlalchemy import ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, generate_id


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("usr"))
    email: Mapped[str]
    role: Mapped[str]  # CS_AGENT / TRUST_SAFETY / ADMIN
    auth_ref: Mapped[str]  # hashed password or SSO reference
    created_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class StoreCreditRedemption(Base):
    __tablename__ = "store_credit_redemptions"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("scr"))
    resolution_id: Mapped[str] = mapped_column(ForeignKey("resolutions.id"))
    code: Mapped[str]  # signed, single-use redemption code
    qr_data: Mapped[str]
    expires_at: Mapped[datetime]
    redeemed_at: Mapped[datetime | None] = mapped_column(default=None)


class RefundRequest(Base):
    __tablename__ = "refund_requests"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("rfd"))
    resolution_id: Mapped[str] = mapped_column(ForeignKey("resolutions.id"))
    stripe_payment_intent_id: Mapped[str]
    stripe_refund_id: Mapped[str | None] = mapped_column(default=None)
    idempotency_key: Mapped[str]
    status: Mapped[str]  # PENDING / CONFIRMED / FAILED
    requested_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)


class LoyaltyCreditLog(Base):
    __tablename__ = "loyalty_credit_logs"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("loy"))
    resolution_id: Mapped[str] = mapped_column(ForeignKey("resolutions.id"))
    points_requested: Mapped[int]
    external_confirmation_id: Mapped[str | None] = mapped_column(default=None)
    requested_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)
    confirmed_at: Mapped[datetime | None] = mapped_column(default=None)


class AuditLogEntry(Base):
    __tablename__ = "audit_log_entries"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("aud"))
    # Polymorphic reference on purpose (e.g. "Resolution", "PolicyConfig") --
    # no FK constraint, so one audit log can describe any entity type, at
    # the cost of the database not enforcing the reference is valid.
    entity_type: Mapped[str]
    entity_id: Mapped[str]
    actor_type: Mapped[str]  # AI_AGENT / POLICY_ENGINE / HUMAN_USER / SYSTEM
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), default=None)
    action: Mapped[str]  # e.g. AUTO_APPROVED, ESCALATED, FLAGGED_FALSE_POSITIVE
    reasoning: Mapped[str]  # why this decision was made
    before_state: Mapped[dict | None] = mapped_column(JSON, default=None)
    after_state: Mapped[dict | None] = mapped_column(JSON, default=None)
    related_customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id"), default=None)
    related_order_id: Mapped[str | None] = mapped_column(ForeignKey("orders.id"), default=None)
    occurred_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)


class PolicyConfig(Base):
    __tablename__ = "policy_configs"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("cfg"))
    # e.g. refund_auto_max_count_90d=6, refund_auto_max_amount_90d=300
    # (shared by all 3 remediation types in V1), complaint_rate_limit_per_day=10
    key: Mapped[str]
    value: Mapped[str]
    updated_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(default=datetime.utcnow)

"""Chunk 1 of the data model -- core order & aggregation.

Mirrors docs/02-architecture/data-model.md and erd-chunk1.mmd exactly:
Customer --(places)--> Order --(generates)--> OrderEvent.
"""
from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, JSON, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, generate_id, utcnow


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("cust"))
    loyalty_membership_id: Mapped[str | None] = mapped_column(default=None)
    email: Mapped[str]
    # bcrypt hash of the customer's password. Nullable: existing customers
    # can't log in until they have one (see app/core/security.py).
    password_hash: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("ord"))
    order_number: Mapped[str]
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id"))
    # BOPIS / SHIP_FROM_DC / SHIP_FROM_STORE / THIRD_PARTY_DELIVERY
    channel: Mapped[str]
    status: Mapped[str]
    promised_at: Mapped[datetime | None] = mapped_column(default=None)
    # Numeric(10, 2) explicitly -- without a declared precision/scale,
    # SQLite stores this as a floating-point REAL, not fixed-point
    # decimal, which can introduce tiny representation errors in a
    # column that's supposed to be exact money (caught when an audit
    # log line printed "$4.9900000000" instead of "$4.99").
    total_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    # The real (test-mode) Stripe PaymentIntent that originally paid for
    # this order -- added when building the Remediation Executor, which
    # needs a real payment to refund against (ADR-003: genuine Stripe API
    # calls, not a faked gateway). Nullable because not every order in a
    # real system would necessarily go through this app's own checkout.
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    customer: Mapped["Customer"] = relationship(back_populates="orders")
    events: Mapped[list["OrderEvent"]] = relationship(back_populates="order")


class OrderEvent(Base):
    __tablename__ = "order_events"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("evt"))
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"))
    # e.g. SUBSTITUTED, SHORT_PICKED, DAMAGED_AT_PICK, DELIVERED, COLD_CHAIN_BREACH
    event_type: Mapped[str]
    item_sku: Mapped[str]
    event_payload: Mapped[dict | None] = mapped_column(JSON, default=None)
    occurred_at: Mapped[datetime]
    source_system: Mapped[str]

    order: Mapped["Order"] = relationship(back_populates="events")

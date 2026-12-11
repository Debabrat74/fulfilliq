"""Data models -- one Python class per table in data-model.md.

Split into files that mirror the ERD chunks, plus one added during
Phase 3 implementation:
- catalog.py     (added in Phase 3: Item -- see catalog.py's own
                  docstring for why)
- order.py       (chunk 1: Customer, Order, OrderEvent)
- claim.py       (chunk 2: Complaint, Claim, Resolution)
- remediation.py (chunk 3: User, StoreCreditRedemption, RefundRequest,
                  LoyaltyCreditLog, AuditLogEntry, PolicyConfig)

Every model shares one Base (see base.py) -- that's what lets Alembic see
all 13 tables at once and generate one migration for all of them, and
what lets a model in one file reference a table defined in another file
(e.g. Resolution.approved_by -> users.id) by table name alone, regardless
of which file is imported first.
"""
from app.models.base import Base
from app.models.catalog import Item
from app.models.order import Customer, Order, OrderEvent
from app.models.claim import Complaint, Claim, Resolution
from app.models.remediation import (
    User,
    StoreCreditRedemption,
    RefundRequest,
    LoyaltyCreditLog,
    AuditLogEntry,
    PolicyConfig,
)

__all__ = [
    "Base",
    "Item",
    "Customer",
    "Order",
    "OrderEvent",
    "Complaint",
    "Claim",
    "Resolution",
    "User",
    "StoreCreditRedemption",
    "RefundRequest",
    "LoyaltyCreditLog",
    "AuditLogEntry",
    "PolicyConfig",
]

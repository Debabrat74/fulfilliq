"""Item catalog -- added during Phase 3 implementation (not one of the
original 12 tables in data-model.md's three ERD chunks).

Why this exists: the Policy Engine needs a real dollar amount for every
resolution (e.g. "refund $4.99 for the damaged eggs"), but nothing in the
original data model stores a per-item price -- Order.total_amount is only
the whole order's total. Rather than inventing flat amounts per issue
type (economically meaningless -- a $50 steak and a $2 apple would get
an identical refund), this table gives every item a real mock price that
the Policy Engine looks up deterministically by SKU.

`sku` here is matched by value against the existing `item_sku` string
columns on OrderEvent and Claim -- not a hard foreign key relationship.
Those columns were designed before this table existed, to hold whatever
SKU string a channel system reports; keeping the lookup by-value (like
AuditLogEntry's polymorphic entity_type/entity_id pattern) avoids having
to retrofit a real FK onto two tables that were built without one, for a
table that's reference/lookup data rather than part of the order
timeline itself.
"""
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, generate_id


class Item(Base):
    __tablename__ = "items"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: generate_id("itm"))
    sku: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # see order.py's note on precision
    is_perishable: Mapped[bool]
    # A common substitution pairing (e.g. 2% milk <-> skim milk), if one
    # exists for this item. Self-referential, by sku (see docstring above
    # on why sku rather than id). Not every item has one -- most don't.
    commonly_substituted_with: Mapped[str | None] = mapped_column(
        ForeignKey("items.sku"), default=None
    )

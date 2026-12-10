"""Shared SQLAlchemy base and the prefixed-ID helper used by every model.

Every table in this project uses a prefixed string ID instead of a plain
auto-incrementing integer (see data-model.md) -- e.g. "cust_4f8a2c91b3d7"
instead of "1". This makes every ID self-describing (obviously a customer,
an order, a claim, etc.) without needing to know which table it came from.
"""
import uuid

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class every model inherits from. SQLAlchemy uses this to track
    every table that exists -- it's how Alembic later knows what to create."""

    pass


def generate_id(prefix: str) -> str:
    """Build a prefixed string ID, e.g. generate_id("cust") -> "cust_4f8a2c91b3d7".

    12 hex characters (48 bits) keeps IDs short and readable while still
    being collision-safe at this project's scale.
    """
    return f"{prefix}_{uuid.uuid4().hex[:12]}"

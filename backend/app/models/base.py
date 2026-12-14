"""Shared SQLAlchemy base and the prefixed-ID helper used by every model.

Every table in this project uses a prefixed string ID instead of a plain
auto-incrementing integer (see data-model.md) -- e.g. "cust_4f8a2c91b3d7"
instead of "1". This makes every ID self-describing (obviously a customer,
an order, a claim, etc.) without needing to know which table it came from.
"""
import uuid
from datetime import datetime, timezone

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


def utcnow() -> datetime:
    """Current time in UTC, timezone-aware.

    Replaces the now-deprecated datetime.utcnow(), which returned a
    timestamp that silently had no timezone attached -- easy to mix up
    with timezone-aware timestamps elsewhere without warning. Every
    model's timestamp default (created_at, submitted_at, etc.) uses
    this instead of calling datetime.utcnow() directly.
    """
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    """Normalizes a datetime that may have lost its timezone info on a
    round trip through SQLite (which has no real timezone-aware storage
    -- a value written as UTC comes back with tzinfo=None) back to
    explicit UTC, so it can be safely compared against utcnow() without
    Python raising "can't compare offset-naive and offset-aware
    datetimes". Safe here specifically because utcnow() is the only way
    a timestamp is ever created in this system -- a naive value always
    means UTC, never some other timezone.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value

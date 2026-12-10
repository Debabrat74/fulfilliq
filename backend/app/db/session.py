"""Database connection setup.

This is the one place that actually talks to the database. Everything
else (models, API routes) borrows a session from here via get_db() rather
than opening its own connection -- that's what lets FastAPI guarantee a
session is always closed after each request, even if that request errors.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

# check_same_thread=False is a SQLite-only quirk: SQLite normally refuses to
# let a connection be used from a different thread than the one that opened
# it, but FastAPI can serve one request's work on a different thread than
# where the session was created. Postgres (production, per ADR-002) doesn't
# have this restriction, so the flag is skipped there.
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=connect_args)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    """FastAPI dependency -- yields one session per request, always closed after."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

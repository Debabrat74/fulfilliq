"""Password hashing and login session tokens.

Passwords are stored only as bcrypt hashes. A session is a signed JWT (HS256,
signed with SECRET_KEY) in an HTTP-only cookie. Each token says what kind of
session it is ("customer" or "agent"), so a customer token can never open the
agent endpoints, and the reverse.
"""
from datetime import timedelta

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings
from app.models.base import utcnow

COOKIE_NAME = "fulfilliq_session"
OPS_COOKIE_NAME = "fulfilliq_ops_session"
CUSTOMER_KIND = "customer"
AGENT_KIND = "agent"
ALGORITHM = "HS256"
BCRYPT_MAX_BYTES = 72  # bcrypt ignores or rejects anything longer

# A real bcrypt hash that matches nothing. Checking a login against it when the
# account doesn't exist makes that attempt take as long as a wrong password,
# so response timing doesn't reveal which emails exist.
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password-never-used", bcrypt.gensalt())


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_BYTES:
        raise ValueError("password is longer than 72 bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str | None) -> bool:
    raw = password.encode("utf-8")
    if len(raw) > BCRYPT_MAX_BYTES:
        return False
    if password_hash is None:
        bcrypt.checkpw(raw, _DUMMY_HASH)  # same work as a real check, then fail
        return False
    try:
        return bcrypt.checkpw(raw, password_hash.encode("utf-8"))
    except ValueError:
        # A malformed stored hash (for example a seed placeholder) fails closed.
        return False


def create_session_token(subject_id: str, kind: str) -> str:
    expires = utcnow() + timedelta(hours=settings.session_expire_hours)
    payload = {"sub": subject_id, "kind": kind, "exp": expires}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def read_session_token(token: str, kind: str) -> str | None:
    """Returns the subject ID if the token is genuine, unexpired, and of the expected kind."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("kind") != kind:
        return None
    subject = payload.get("sub")
    return subject if isinstance(subject, str) else None

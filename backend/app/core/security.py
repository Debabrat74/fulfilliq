"""Password hashing and login session tokens for customers.

Passwords are stored only as bcrypt hashes, never in plain text. A login
session is a signed JWT (HS256, signed with SECRET_KEY) that the server
hands back in an HTTP-only cookie, so browser JavaScript cannot read it.
"""
from datetime import timedelta

import bcrypt
from jose import JWTError, jwt

from app.core.config import settings
from app.models.base import utcnow

COOKIE_NAME = "fulfilliq_session"
ALGORITHM = "HS256"
BCRYPT_MAX_BYTES = 72  # bcrypt ignores or rejects anything longer

# A real bcrypt hash that matches nothing. Checking a login against it when
# the email is unknown makes an unknown-email attempt take as long as a
# wrong-password one, so response timing doesn't reveal which emails exist.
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
    return bcrypt.checkpw(raw, password_hash.encode("utf-8"))


def create_session_token(customer_id: str) -> str:
    expires = utcnow() + timedelta(hours=settings.session_expire_hours)
    return jwt.encode({"sub": customer_id, "exp": expires}, settings.secret_key, algorithm=ALGORITHM)


def read_session_token(token: str) -> str | None:
    """Returns the customer ID if the token is genuine and unexpired, else None."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None
    subject = payload.get("sub")
    return subject if isinstance(subject, str) else None

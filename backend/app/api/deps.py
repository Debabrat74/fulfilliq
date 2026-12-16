"""Shared FastAPI dependencies: who is logged in, and which Claude client to use."""
from anthropic import Anthropic
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import AGENT_KIND, COOKIE_NAME, CUSTOMER_KIND, OPS_COOKIE_NAME, read_session_token
from app.db.session import get_db
from app.models.order import Customer
from app.models.remediation import User

# Roles allowed into the ops endpoints (api-contract.md, chunk 2).
AGENT_ROLES = ("CS_AGENT", "ADMIN")


def get_current_customer(request: Request, db: Session = Depends(get_db)) -> Customer:
    """Returns the logged-in customer, or 401. The ID comes only from the signed
    cookie, never from the request body (api-contract.md)."""
    token = request.cookies.get(COOKIE_NAME)
    customer_id = read_session_token(token, CUSTOMER_KIND) if token else None
    customer = db.get(Customer, customer_id) if customer_id else None
    if customer is None:
        raise HTTPException(status_code=401, detail="not_logged_in")
    return customer


def get_current_agent(request: Request, db: Session = Depends(get_db)) -> User:
    """Returns the logged-in CS agent or admin. 401 if not logged in, 403 if the
    account's role isn't allowed into the ops endpoints."""
    token = request.cookies.get(OPS_COOKIE_NAME)
    user_id = read_session_token(token, AGENT_KIND) if token else None
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="not_logged_in")
    if user.role not in AGENT_ROLES:
        raise HTTPException(status_code=403, detail="role_not_permitted")
    return user


def get_current_admin(agent: User = Depends(get_current_agent)) -> User:
    """Dashboard routes are admin-only for now (see api/dashboard.py). A CS agent
    who is logged in gets 403, not 401, so the page can say why."""
    if agent.role != "ADMIN":
        raise HTTPException(status_code=403, detail="role_not_permitted")
    return agent


def get_claude_client() -> Anthropic | None:
    """A missing or broken API key returns None instead of crashing the request.
    The Claim Interpreter then fails closed and escalates (threat-model.md, Threat 5)."""
    try:
        return Anthropic(api_key=settings.anthropic_api_key or None)
    except Exception:
        return None

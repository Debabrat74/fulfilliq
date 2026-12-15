"""Shared FastAPI dependencies -- right now, just "who is logged in?"."""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import COOKIE_NAME, read_session_token
from app.db.session import get_db
from app.models.order import Customer


def get_current_customer(request: Request, db: Session = Depends(get_db)) -> Customer:
    """Returns the logged-in customer, or 401. The customer ID comes only from
    the signed session cookie, never from the request body (api-contract.md)."""
    token = request.cookies.get(COOKIE_NAME)
    customer_id = read_session_token(token) if token else None
    customer = db.get(Customer, customer_id) if customer_id else None
    if customer is None:
        raise HTTPException(status_code=401, detail="not_logged_in")
    return customer

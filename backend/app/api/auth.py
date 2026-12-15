"""Customer login, logout, and "who am I" -- see app/core/security.py.

Failed logins always return the same 401 body, whether the email is unknown
or the password is wrong, so the endpoint never reveals which emails exist.
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_customer
from app.core.config import settings
from app.core.security import COOKIE_NAME, CUSTOMER_KIND, create_session_token, verify_password
from app.db.session import get_db
from app.models.order import Customer
from app.schemas.auth import LoginRequest, LoginResponse

router = APIRouter(prefix="/v1/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest, response: Response, db: Session = Depends(get_db)) -> LoginResponse:
    email = request.email.strip().lower()
    customer = db.scalar(select(Customer).where(Customer.email == email))
    # The password check always runs, even for an unknown email, so timing
    # doesn't reveal which emails exist.
    password_ok = verify_password(request.password, customer.password_hash if customer is not None else None)
    if customer is None or not password_ok:
        raise HTTPException(status_code=401, detail="invalid_credentials")

    response.set_cookie(
        COOKIE_NAME,
        create_session_token(customer.id, CUSTOMER_KIND),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_expire_hours * 3600,
    )
    return LoginResponse(customer_id=customer.id, email=customer.email)


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/me", response_model=LoginResponse)
def me(customer: Customer = Depends(get_current_customer)) -> LoginResponse:
    return LoginResponse(customer_id=customer.id, email=customer.email)

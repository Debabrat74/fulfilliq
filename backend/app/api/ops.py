"""Agent-facing endpoints: login, the escalation queue, and human decisions.

Every route here needs an agent session (a separate cookie from the customer
one) with role CS_AGENT or ADMIN. See api-contract.md, chunk 2.
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_agent
from app.core.config import settings
from app.core.security import AGENT_KIND, OPS_COOKIE_NAME, create_session_token, verify_password
from app.db.session import get_db
from app.models.remediation import User
from app.schemas.auth import LoginRequest
from app.schemas.ops import (
    AgentLoginResponse,
    ApproveRequest,
    ComplaintDetail,
    QueueResponse,
    RejectRequest,
    ResolutionDecisionResponse,
)
from app.services.ops_service import OpsError, complaint_detail, decide_resolution, list_queue

router = APIRouter(prefix="/v1/ops", tags=["ops"])


def _raise(exc: OpsError):
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.post("/login", response_model=AgentLoginResponse)
def agent_login(request: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AgentLoginResponse:
    email = request.email.strip().lower()
    # Any staff account can log in. The role check happens on each protected route,
    # so a Trust & Safety user gets a 403 there, not a misleading login failure.
    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(request.password, user.auth_ref if user is not None else None)
    if user is None or not password_ok:
        raise HTTPException(status_code=401, detail="invalid_credentials")
    response.set_cookie(
        OPS_COOKIE_NAME,
        create_session_token(user.id, AGENT_KIND),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=settings.session_expire_hours * 3600,
    )
    return AgentLoginResponse(user_id=user.id, email=user.email, role=user.role)


@router.post("/logout")
def agent_logout(response: Response) -> dict:
    response.delete_cookie(OPS_COOKIE_NAME)
    return {"status": "logged_out"}


@router.get("/me", response_model=AgentLoginResponse)
def agent_me(agent: User = Depends(get_current_agent)) -> AgentLoginResponse:
    return AgentLoginResponse(user_id=agent.id, email=agent.email, role=agent.role)


@router.get("/queue", response_model=QueueResponse)
def queue(agent: User = Depends(get_current_agent), db: Session = Depends(get_db)) -> QueueResponse:
    return list_queue(db)


@router.get("/complaints/{complaint_id}", response_model=ComplaintDetail)
def complaint(
    complaint_id: str,
    agent: User = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> ComplaintDetail:
    try:
        return complaint_detail(db, complaint_id)
    except OpsError as exc:
        _raise(exc)


@router.post("/resolutions/{resolution_id}/approve", response_model=ResolutionDecisionResponse)
def approve_resolution(
    resolution_id: str,
    body: ApproveRequest | None = None,
    agent: User = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> ResolutionDecisionResponse:
    reasoning = (body.note if body is not None and body.note else "Approved by agent.")
    try:
        return decide_resolution(db, agent, resolution_id, approve=True, reasoning=reasoning)
    except OpsError as exc:
        _raise(exc)


@router.post("/resolutions/{resolution_id}/reject", response_model=ResolutionDecisionResponse)
def reject_resolution(
    resolution_id: str,
    body: RejectRequest,
    agent: User = Depends(get_current_agent),
    db: Session = Depends(get_db),
) -> ResolutionDecisionResponse:
    try:
        return decide_resolution(db, agent, resolution_id, approve=False, reasoning=body.reason)
    except OpsError as exc:
        _raise(exc)

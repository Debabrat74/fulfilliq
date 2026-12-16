"""Trust & Safety dashboard endpoints (api-contract.md, chunk 3).

Admin accounts only for now. The PRD names Trust & Safety as the audience, but
that role has no login path yet, so admin is the stand-in until it does.
"""
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.db.session import get_db
from app.models.remediation import User
from app.schemas.dashboard import AuditLogResponse, FlagRequest, FlagResponse, MetricsResponse
from app.services.dashboard_service import DashboardError, audit_log, flag_resolution, metrics

router = APIRouter(tags=["dashboard"])
PAGE = Path(__file__).resolve().parent.parent / "static" / "dashboard.html"


def _raise(exc: DashboardError):
    raise HTTPException(status_code=exc.status_code, detail=exc.detail)


@router.get("/v1/dashboard/metrics", response_model=MetricsResponse)
def get_metrics(
    window_days: int = Query(30, ge=1, le=365),
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> MetricsResponse:
    return metrics(db, window_days)


@router.get("/v1/dashboard/audit-log", response_model=AuditLogResponse)
def get_audit_log(
    entity_type: str | None = None,
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=500),
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AuditLogResponse:
    return audit_log(db, entity_type=entity_type, from_=from_, to=to, limit=limit)


@router.post("/v1/dashboard/resolutions/{resolution_id}/flag", response_model=FlagResponse)
def flag(
    resolution_id: str,
    request: FlagRequest,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> FlagResponse:
    try:
        return flag_resolution(db, admin, resolution_id, request.reason)
    except DashboardError as exc:
        _raise(exc)


@router.get("/dashboard", include_in_schema=False)
def dashboard_page() -> FileResponse:
    return FileResponse(PAGE)

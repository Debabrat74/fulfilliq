"""POST /v1/complaints and GET /v1/complaints/{id} (api-contract.md, sections 2-3).

Everything here runs for a logged-in customer. The customer ID comes only from
the session cookie. Business logic lives in app/services/complaint_pipeline.py.
"""
from anthropic import Anthropic
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_claude_client, get_current_customer
from app.db.session import get_db
from app.models.claim import Complaint
from app.models.order import Customer
from app.schemas.complaints import ComplaintRequest, ComplaintResponse
from app.services.complaint_pipeline import ComplaintError, build_complaint_response, submit_complaint

router = APIRouter(prefix="/v1/complaints", tags=["complaints"])


@router.post("", response_model=ComplaintResponse)
def create_complaint(
    request: ComplaintRequest,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
    client: Anthropic | None = Depends(get_claude_client),
) -> ComplaintResponse:
    try:
        complaint = submit_complaint(db, customer, request.order_id, request.raw_text, client=client)
    except ComplaintError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail)
    return build_complaint_response(db, complaint)


@router.get("/{complaint_id}", response_model=ComplaintResponse)
def get_complaint(
    complaint_id: str,
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
) -> ComplaintResponse:
    complaint = db.get(Complaint, complaint_id)
    # Missing and someone else's both return the same 403, so IDs can't be probed.
    if complaint is None or complaint.customer_id != customer.id:
        raise HTTPException(status_code=403, detail="complaint_not_found_for_customer")
    return build_complaint_response(db, complaint)

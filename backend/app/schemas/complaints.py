"""Pydantic schemas for POST and GET /v1/complaints (api-contract.md, sections 2-3)."""
from datetime import datetime

from pydantic import BaseModel, Field


class ComplaintRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=64)
    raw_text: str = Field(min_length=1, max_length=1000)


class StoreCreditOut(BaseModel):
    code: str
    qr_data: str
    expires_at: datetime


class ResolutionOut(BaseModel):
    remediation_type: str
    amount: float
    status: str
    store_credit: StoreCreditOut | None = None


class ClaimOut(BaseModel):
    claim_id: str
    issue_type: str
    corroborated: bool
    resolution: ResolutionOut | None = None


class ComplaintResponse(BaseModel):
    complaint_id: str
    status: str
    claims: list[ClaimOut]
    message: str

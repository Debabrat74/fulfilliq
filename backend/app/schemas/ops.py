"""Pydantic schemas for the ops endpoints (api-contract.md, sections 4-6)."""
from datetime import datetime

from pydantic import BaseModel, Field


class AgentLoginResponse(BaseModel):
    user_id: str
    email: str
    role: str


class ResolutionDetail(BaseModel):
    resolution_id: str
    remediation_type: str
    amount: float
    status: str


class ClaimDetail(BaseModel):
    claim_id: str
    issue_type: str
    matched_event_id: str | None = None
    match_confidence: float | None = None
    corroborated: bool
    resolution: ResolutionDetail | None = None


class QueueItem(BaseModel):
    complaint_id: str
    order_number: str
    submitted_at: datetime
    waiting_minutes: int
    claims: list[ClaimDetail]


class QueueResponse(BaseModel):
    queue: list[QueueItem]


class EventDetail(BaseModel):
    event_type: str
    item_sku: str
    occurred_at: datetime


class OrderDetail(BaseModel):
    id: str
    order_number: str
    channel: str
    promised_at: datetime | None = None
    total_amount: float
    events: list[EventDetail]


class AuditEntry(BaseModel):
    action: str
    actor_type: str
    reasoning: str
    occurred_at: datetime


class ComplaintDetail(BaseModel):
    complaint_id: str
    raw_text: str
    status: str
    submitted_at: datetime
    order: OrderDetail
    claims: list[ClaimDetail]
    audit_trail: list[AuditEntry]


class ApproveRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class RejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ResolutionDecisionResponse(BaseModel):
    resolution_id: str
    status: str
    complaint_status: str

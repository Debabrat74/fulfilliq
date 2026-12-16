"""Pydantic schemas for the dashboard endpoints (api-contract.md, chunk 3)."""
from pydantic import BaseModel, Field


class TimingBlock(BaseModel):
    count: int
    median_seconds: int | None
    p90_seconds: int | None


class TimeToResolution(BaseModel):
    auto_resolved: TimingBlock
    human_resolved: TimingBlock


class FalseApproval(BaseModel):
    auto_approvals_completed: int
    flagged: int


class MetricsResponse(BaseModel):
    window_days: int
    complaints_decided: int
    deflection_rate: float | None
    time_to_resolution: TimeToResolution
    false_approval_rate: float | None
    false_approval: FalseApproval


class AuditEntry(BaseModel):
    id: str
    entity_type: str
    entity_id: str
    actor_type: str
    action: str
    reasoning: str
    occurred_at: str  # ISO 8601, UTC


class AuditLogResponse(BaseModel):
    entries: list[AuditEntry]


class FlagRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class FlagResponse(BaseModel):
    resolution_id: str
    flagged_false_positive: bool

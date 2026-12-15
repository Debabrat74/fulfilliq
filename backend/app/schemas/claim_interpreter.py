"""Pydantic schemas for the Claim Interpreter's output (threat-model.md, Threat 5).

These models define the exact shape Claude must return when it fills in the
`record_claims` tool. Claude's output is untrusted external input, so it is
validated against these models before the Policy Engine ever sees it. Any
validation failure means the complaint fails closed and is escalated to a
human -- nothing here guesses or repairs bad data.
"""
from typing import Literal

from pydantic import BaseModel, Field

# The six issue types from data-model.md / the PRD's issue-to-remediation table.
IssueType = Literal[
    "DAMAGED",
    "SPOILED",
    "WRONG_ITEM",
    "MISSING_ITEM",
    "BAD_SUBSTITUTION",
    "DUPLICATE",
]


class InterpretedClaim(BaseModel):
    item_sku: str = Field(min_length=1)
    issue_type: IssueType
    # The OrderEvent Claude says corroborates this claim. None means no event
    # matches. The Policy Engine re-checks this ID independently (Threat 3),
    # so Claude's word is never the last word.
    matched_event_id: str | None = None
    match_confidence: float = Field(ge=0.0, le=1.0)


class InterpretationResult(BaseModel):
    # An empty list is a valid answer: it means Claude found no grounded
    # claim. The service layer escalates that case explicitly, with its own
    # reason, rather than treating it as a validation error.
    claims: list[InterpretedClaim]

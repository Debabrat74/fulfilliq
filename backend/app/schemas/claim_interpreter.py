"""Pydantic schemas for the Claim Interpreter's output (threat-model.md, Threat 5).

These models define the exact shape Claude must return when it fills in the
`record_claims` tool. Claude's output is untrusted external input, so it is
validated against these models before anything downstream acts on it. Any
validation failure means the complaint fails closed and is escalated to a
human. Nothing here guesses or repairs bad data.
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

# COMPLAINT is the default. NOT_A_COMPLAINT means the message reports no
# problem at all (for example "thanks"). It is only valid with an empty claims list.
MessageType = Literal["COMPLAINT", "NOT_A_COMPLAINT"]


class InterpretedClaim(BaseModel):
    item_sku: str = Field(min_length=1)
    issue_type: IssueType
    # The OrderEvent Claude says corroborates this claim. None means no event
    # matches. The Policy Engine re-checks this ID independently (Threat 3),
    # so Claude's word is never the last word.
    matched_event_id: str | None = None
    match_confidence: float = Field(ge=0.0, le=1.0)


class InterpretationResult(BaseModel):
    message_type: MessageType = "COMPLAINT"
    # Only used for NOT_A_COMPLAINT. It is checked by reply_guard before the customer sees it.
    reply: str | None = None
    # An empty list is a valid answer. For a COMPLAINT it means no grounded claim
    # was found, which the service escalates with its own reason. For a
    # NOT_A_COMPLAINT it is the expected answer.
    claims: list[InterpretedClaim]

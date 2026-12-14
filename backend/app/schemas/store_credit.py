"""Pydantic schemas for POST /v1/store-credit/redeem (api-contract.md #15).

Pydantic validates the shape of what crosses the API boundary in both
directions -- the same "never trust unvalidated input" principle applied
to our own API consumers, not just to the LLM's output (threat-model.md
Threat 5).
"""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel


class RedeemRequest(BaseModel):
    code: str


class RedeemResponse(BaseModel):
    code: str
    status: str
    amount: Decimal
    redeemed_at: datetime

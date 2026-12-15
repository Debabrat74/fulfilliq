"""Pydantic schemas for GET /v1/orders/recent (api-contract.md, section 1)."""
from datetime import datetime

from pydantic import BaseModel


class OrderSummary(BaseModel):
    id: str
    order_number: str
    channel: str
    status: str
    total_amount: float
    promised_at: datetime | None = None
    created_at: datetime


class RecentOrdersResponse(BaseModel):
    orders: list[OrderSummary]

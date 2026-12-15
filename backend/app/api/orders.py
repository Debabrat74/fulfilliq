"""GET /v1/orders/recent -- lets a customer pick which order a complaint is about.

Only the logged-in customer's orders from the last 30 days are returned. The
customer ID comes only from the session cookie (api-contract.md).
"""
from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_customer
from app.db.session import get_db
from app.models.base import utcnow
from app.models.order import Customer, Order
from app.schemas.orders import OrderSummary, RecentOrdersResponse

# A fixed application constant, not a PolicyConfig row: it doesn't move money
# or change autonomy, so it doesn't need to be tunable without a deploy.
ORDERS_RECENT_WINDOW_DAYS = 30

router = APIRouter(prefix="/v1/orders", tags=["orders"])


@router.get("/recent", response_model=RecentOrdersResponse)
def recent_orders(
    customer: Customer = Depends(get_current_customer),
    db: Session = Depends(get_db),
) -> RecentOrdersResponse:
    cutoff = utcnow() - timedelta(days=ORDERS_RECENT_WINDOW_DAYS)
    rows = db.scalars(
        select(Order)
        .where(Order.customer_id == customer.id, Order.created_at >= cutoff)
        .order_by(Order.created_at.desc())
    ).all()
    return RecentOrdersResponse(
        orders=[
            OrderSummary(
                id=o.id,
                order_number=o.order_number,
                channel=o.channel,
                status=o.status,
                total_amount=float(o.total_amount),
                promised_at=o.promised_at,
                created_at=o.created_at,
            )
            for o in rows
        ]
    )

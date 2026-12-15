"""One real call to Claude, to confirm the live API accepts our tool definition.

Run by hand from the backend folder, not part of pytest, because it spends a
few fractions of a cent of real money:

    python -m scripts.check_claim_interpreter_live

It builds a throwaway in-memory order (nothing touches fulfilliq_dev.db),
sends one complaint through interpret_complaint with the real Anthropic
client, and prints what came back. The API key is read from .env and is
never printed.
"""
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Base, Complaint, Customer, Item, Order, OrderEvent
from app.models.base import utcnow
from app.models.remediation import AuditLogEntry
from app.services.claim_interpreter import interpret_complaint


def main() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        customer = Customer(email="live-check@example.com")
        db.add(customer)
        db.flush()
        order = Order(
            order_number="LIVE-1", customer_id=customer.id, channel="BOPIS",
            status="DELIVERED", total_amount=Decimal("8.98"),
        )
        db.add(order)
        db.flush()
        event = OrderEvent(
            order_id=order.id, event_type="DAMAGED_AT_PICK", item_sku="SKU-EGGS-DOZEN",
            occurred_at=utcnow(), source_system="DC_WMS",
            event_payload={"note": "carton crushed during pick"},
        )
        db.add(event)
        db.add(Item(sku="SKU-EGGS-DOZEN", name="Large Eggs, Dozen", unit_price=Decimal("4.99"), is_perishable=True))
        db.add(Item(sku="SKU-MILK-2PCT", name="Whole Milk, 2%, 1 Gallon", unit_price=Decimal("3.99"), is_perishable=True))
        complaint = Complaint(
            order_id=order.id, customer_id=customer.id,
            raw_text="The eggs arrived with the whole carton smashed, every egg broken.",
        )
        db.add(complaint)
        db.flush()

        print(f"Model: {settings.claude_model}")
        claims = interpret_complaint(db, complaint)
        db.flush()

        print(f"Complaint status: {complaint.status}")
        print(f"Claims created: {len(claims)}")
        for c in claims:
            print(f"  - sku={c.item_sku} issue={c.issue_type} "
                  f"matched_event={c.matched_event_id} confidence={c.match_confidence}")
        print("Audit log:")
        for entry in db.scalars(select(AuditLogEntry).where(AuditLogEntry.entity_id == complaint.id)):
            print(f"  - {entry.action}: {entry.reasoning}")


if __name__ == "__main__":
    main()

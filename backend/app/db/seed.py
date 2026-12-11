"""Seed the dev database with a small, realistic set of rows.

Run with: python -m app.db.seed

This is NOT how the app creates data in real use -- customers place real
orders, events come from real fulfillment systems, and complaints come
from real customers. This script exists purely so there's something to
look at and query against while building and testing the rest of the
app, instead of staring at 13 empty tables.

Covers one example of each of the three remediation types (per the
issue_type -> remediation_type table in data-model.md):
  - BAD_SUBSTITUTION -> LOYALTY_POINTS
  - DAMAGED          -> REFUND
  - WRONG_ITEM       -> STORE_CREDIT

Running this twice adds a second copy of everything (it always creates
new rows, it never checks for existing ones). For a clean slate, delete
fulfilliq_dev.db and re-run `alembic upgrade head` first.
"""
from datetime import timedelta
from decimal import Decimal

from app.db.session import SessionLocal
from app.models import (
    Claim,
    Item,
    Complaint,
    Customer,
    Order,
    OrderEvent,
    PolicyConfig,
    Resolution,
    User,
)
from app.models.base import utcnow


def seed() -> None:
    db = SessionLocal()
    try:
        # --- Users -----------------------------------------------------
        admin = User(email="admin@fulfilliq.com", role="ADMIN", auth_ref="seed-not-a-real-hash")
        agent = User(email="agent@fulfilliq.com", role="CS_AGENT", auth_ref="seed-not-a-real-hash")
        trust_safety = User(
            email="trustsafety@fulfilliq.com", role="TRUST_SAFETY", auth_ref="seed-not-a-real-hash"
        )
        db.add_all([admin, agent, trust_safety])
        db.flush()  # assigns real IDs now, without committing yet, so FKs below can use them

        # --- Policy config (mirrors app/core/config.py's dev defaults) -----
        db.add_all(
            [
                PolicyConfig(key="refund_auto_max_count_90d", value="6", updated_by=admin.id),
                PolicyConfig(key="refund_auto_max_amount_90d", value="300.0", updated_by=admin.id),
                PolicyConfig(key="complaint_rate_limit_per_day", value="10", updated_by=admin.id),
            ]
        )

        # --- Item catalog (added in Phase 3 -- see models/catalog.py) -----
        # 10 perishable + 10 non-perishable items with mock grocery prices.
        # The Policy Engine looks these up by sku to decide a resolution's
        # dollar amount -- deterministically, from real reference data,
        # never guessed or left to the LLM (see threat-model.md Threat 4).
        catalog_rows = [
            # -- Perishable (10) --
            Item(sku="SKU-MILK-2PCT", name="2% Milk, 1 Gallon",
                 unit_price=Decimal("4.49"), is_perishable=True),
            Item(sku="SKU-MILK-SKIM", name="Skim Milk, 1 Gallon",
                 unit_price=Decimal("4.29"), is_perishable=True),
            Item(sku="SKU-EGGS-DOZEN", name="Large Eggs, Dozen",
                 unit_price=Decimal("4.99"), is_perishable=True),
            Item(sku="SKU-CHICKEN-BREAST", name="Boneless Chicken Breast, 1 lb",
                 unit_price=Decimal("5.49"), is_perishable=True),
            Item(sku="SKU-GRND-BEEF", name="Ground Beef 80/20, 1 lb",
                 unit_price=Decimal("6.29"), is_perishable=True),
            Item(sku="SKU-STRAWBERRY", name="Strawberries, 1 lb",
                 unit_price=Decimal("3.99"), is_perishable=True),
            Item(sku="SKU-SPINACH-BAG", name="Baby Spinach, 5 oz bag",
                 unit_price=Decimal("3.49"), is_perishable=True),
            Item(sku="SKU-YOGURT-GRK", name="Greek Yogurt, 32 oz",
                 unit_price=Decimal("5.99"), is_perishable=True),
            Item(sku="SKU-DELI-TURKEY", name="Sliced Deli Turkey, 1 lb",
                 unit_price=Decimal("7.99"), is_perishable=True),
            Item(sku="SKU-ICE-CREAM", name="Vanilla Ice Cream, 1.5 qt",
                 unit_price=Decimal("4.99"), is_perishable=True),
            # -- Non-perishable (10) --
            Item(sku="SKU-CHIPS-BAG", name="BBQ Potato Chips, Family Size",
                 unit_price=Decimal("3.49"), is_perishable=False),
            Item(sku="SKU-CEREAL-BOX", name="Whole Grain Cereal, 18 oz",
                 unit_price=Decimal("4.79"), is_perishable=False),
            Item(sku="SKU-PASTA-BOX", name="Pasta, 16 oz",
                 unit_price=Decimal("1.99"), is_perishable=False),
            Item(sku="SKU-RICE-BAG", name="White Rice, 5 lb",
                 unit_price=Decimal("4.49"), is_perishable=False),
            Item(sku="SKU-CANNED-SOUP", name="Canned Soup, 10.5 oz",
                 unit_price=Decimal("2.29"), is_perishable=False),
            Item(sku="SKU-PEANUT-BUTTER", name="Peanut Butter, 16 oz",
                 unit_price=Decimal("3.99"), is_perishable=False),
            Item(sku="SKU-COFFEE-BAG", name="Ground Coffee, 12 oz",
                 unit_price=Decimal("8.99"), is_perishable=False),
            Item(sku="SKU-PAPER-TOWEL", name="Paper Towels, 6-pack",
                 unit_price=Decimal("9.99"), is_perishable=False),
            Item(sku="SKU-SODA-12PK", name="Soda, 12-pack cans",
                 unit_price=Decimal("6.49"), is_perishable=False),
            Item(sku="SKU-GRANOLA-BAR", name="Granola Bars, 8-pack",
                 unit_price=Decimal("3.99"), is_perishable=False),
        ]
        db.add_all(catalog_rows)
        db.flush()

        # A couple of realistic substitution pairings (most items don't
        # have one -- these are the exceptions, not the rule).
        by_sku = {item.sku: item for item in catalog_rows}
        by_sku["SKU-MILK-2PCT"].commonly_substituted_with = "SKU-MILK-SKIM"
        by_sku["SKU-CEREAL-BOX"].commonly_substituted_with = "SKU-GRANOLA-BAR"
        db.flush()

        # --- Customers -------------------------------------------------
        jane = Customer(email="jane.doe@example.com", loyalty_membership_id="LOY100234")
        sam = Customer(email="sam.lee@example.com")
        db.add_all([jane, sam])
        db.flush()

        # --- Orders ------------------------------------------------------
        now = utcnow()
        order1 = Order(
            order_number="FQ-100001", customer_id=jane.id, channel="BOPIS", status="DELIVERED",
            promised_at=now - timedelta(days=2, hours=1), total_amount=Decimal("54.97"),
        )
        order2 = Order(
            order_number="FQ-100002", customer_id=jane.id, channel="SHIP_FROM_DC", status="DELIVERED",
            promised_at=now - timedelta(days=1, hours=3), total_amount=Decimal("112.50"),
        )
        order3 = Order(
            order_number="FQ-100003", customer_id=sam.id, channel="THIRD_PARTY_DELIVERY",
            status="DELIVERED", promised_at=now - timedelta(hours=6), total_amount=Decimal("38.20"),
        )
        db.add_all([order1, order2, order3])
        db.flush()

        # --- Order events (the real-world facts the Policy Engine will
        # check complaints against -- see threat-model.md's corroboration
        # mapping) -----------------------------------------------------
        evt_substituted = OrderEvent(
            order_id=order1.id, event_type="SUBSTITUTED", item_sku="SKU-MILK-2PCT",
            event_payload={"original_sku": "SKU-MILK-2PCT", "substituted_sku": "SKU-MILK-SKIM"},
            occurred_at=order1.promised_at - timedelta(hours=1), source_system="BOPIS_PICK_APP",
        )
        evt_damaged = OrderEvent(
            order_id=order2.id, event_type="DAMAGED_AT_PICK", item_sku="SKU-EGGS-DOZEN",
            event_payload={"note": "carton crushed during pick"},
            occurred_at=order2.promised_at - timedelta(hours=2), source_system="DC_WMS",
        )
        evt_short_picked = OrderEvent(
            order_id=order3.id, event_type="SHORT_PICKED", item_sku="SKU-CHIPS-BAG",
            event_payload={"note": "wrong bag size picked"},
            occurred_at=order3.promised_at - timedelta(hours=1), source_system="THIRD_PARTY_APP",
        )
        evt_delivered = OrderEvent(
            order_id=order1.id, event_type="DELIVERED", item_sku="SKU-MILK-SKIM",
            occurred_at=order1.promised_at, source_system="BOPIS_PICK_APP",
        )
        db.add_all([evt_substituted, evt_damaged, evt_short_picked, evt_delivered])
        db.flush()

        # --- Complaints --------------------------------------------------
        cmp1 = Complaint(
            order_id=order1.id, customer_id=jane.id,
            raw_text="You substituted my 2% milk for skim without asking -- I specifically need 2%.",
        )
        cmp2 = Complaint(
            order_id=order2.id, customer_id=jane.id,
            raw_text="The eggs arrived with the whole carton smashed, every egg broken.",
        )
        cmp3 = Complaint(
            order_id=order3.id, customer_id=sam.id,
            raw_text="I ordered BBQ chips but got a completely different bag.",
        )
        db.add_all([cmp1, cmp2, cmp3])
        db.flush()

        # --- Claims (one per complaint here, for simplicity) --------------
        clm1 = Claim(
            complaint_id=cmp1.id, item_sku="SKU-MILK-2PCT", issue_type="BAD_SUBSTITUTION",
            matched_event_id=evt_substituted.id, match_confidence=0.94, corroborated=True,
        )
        clm2 = Claim(
            complaint_id=cmp2.id, item_sku="SKU-EGGS-DOZEN", issue_type="DAMAGED",
            matched_event_id=evt_damaged.id, match_confidence=0.88, corroborated=True,
        )
        clm3 = Claim(
            complaint_id=cmp3.id, item_sku="SKU-CHIPS-BAG", issue_type="WRONG_ITEM",
            matched_event_id=evt_short_picked.id, match_confidence=0.81, corroborated=True,
        )
        db.add_all([clm1, clm2, clm3])
        db.flush()

        # --- Resolutions (per the issue_type -> remediation_type mapping
        # in data-model.md) ------------------------------------------------
        db.add_all(
            [
                Resolution(
                    # $4.49 -- the catalog price of SKU-MILK-2PCT, the
                    # originally-ordered item this claim is about.
                    claim_id=clm1.id, remediation_type="LOYALTY_POINTS", amount=Decimal("4.49"),
                    autonomy_tier="AUTO", status="AUTO_APPROVED", completed_at=utcnow(),
                ),
                Resolution(
                    claim_id=clm2.id, remediation_type="REFUND", amount=Decimal("4.99"),
                    autonomy_tier="AUTO", status="AUTO_APPROVED", completed_at=utcnow(),
                ),
                Resolution(
                    claim_id=clm3.id, remediation_type="STORE_CREDIT", amount=Decimal("3.49"),
                    autonomy_tier="AUTO", status="AUTO_APPROVED", completed_at=utcnow(),
                ),
            ]
        )

        db.commit()
        print(
            "Seeded: 3 users, 3 policy configs, 20 catalog items, 2 customers, "
            "3 orders, 4 order events, 3 complaints, 3 claims, 3 resolutions."
        )
    finally:
        db.close()


if __name__ == "__main__":
    seed()

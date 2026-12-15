"""The Policy Engine -- FulfillIQ's deterministic, rule-based decision maker.

Per ADR-001, no ML model is involved in approval decisions: every output
here comes from a fixed lookup table or a threshold comparison, which is
what makes it possible to point at the exact rule and exact number behind
any approval or escalation (the whole point of this component, by design,
not an afterthought).

What this module does NOT do: it never calls Stripe or the Loyalty
service, and holds no credentials for either. Per threat-model.md's
Threat 4, that is the Remediation Executor's job -- a separate,
not-yet-built component, only ever invoked after this module has already
decided something. This module's Resolution rows only ever end up
AUTO_APPROVED or PENDING_HUMAN_APPROVAL -- nothing here moves real money
or points.
"""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.base import utcnow
from app.models.catalog import Item
from app.models.claim import Claim, Complaint, Resolution
from app.models.order import OrderEvent
from app.models.remediation import AuditLogEntry, PolicyConfig

# --- Fixed rule tables (ADR-001: deterministic, not learned) ---------------

# Threat 3's three-part grounding check, part 3: which OrderEvent.event_type
# values are compatible with each Claim.issue_type. DAMAGED/SPOILED and
# WRONG_ITEM/DUPLICATE are exactly as named in threat-model.md; MISSING_ITEM
# and BAD_SUBSTITUTION extend the same idea to the two issue types the
# threat model didn't spell out explicitly (MISSING_ITEM: the picker came up
# short, same as a SHORT_PICKED wrong-item case; BAD_SUBSTITUTION: directly
# a SUBSTITUTED event, nothing else).
COMPATIBLE_EVENT_TYPES = {
    "DAMAGED": {"DAMAGED_AT_PICK", "COLD_CHAIN_BREACH"},
    "SPOILED": {"DAMAGED_AT_PICK", "COLD_CHAIN_BREACH"},
    "WRONG_ITEM": {"SUBSTITUTED", "SHORT_PICKED"},
    "DUPLICATE": {"SUBSTITUTED", "SHORT_PICKED"},
    "MISSING_ITEM": {"SHORT_PICKED"},
    "BAD_SUBSTITUTION": {"SUBSTITUTED"},
}

# The issue_type -> remediation_type table from data-model.md.
REMEDIATION_TYPE_BY_ISSUE = {
    "DAMAGED": "REFUND",
    "SPOILED": "REFUND",
    "MISSING_ITEM": "REFUND",
    "DUPLICATE": "REFUND",
    "WRONG_ITEM": "STORE_CREDIT",
    "BAD_SUBSTITUTION": "LOYALTY_POINTS",
}

# Resolution statuses that count as "the customer actually got this" for
# the trailing 90-day caps -- a rejected or still-pending one doesn't count
# against the customer.
COUNTS_TOWARD_90D_CAP = {"AUTO_APPROVED", "APPROVED_BY_HUMAN", "COMPLETED"}


def _check_corroboration(db: Session, claim: Claim, complaint: Complaint) -> tuple[bool, str]:
    """The three-part grounding check from threat-model.md's Threat 3.

    A hallucinated match can point at a real OrderEvent that's still the
    wrong one -- so confirming matched_event_id resolves to a real row
    isn't enough on its own. All three of these must hold:
      1. the event belongs to the same order as the complaint
      2. the event's item_sku matches the claim's item_sku
      3. the event's event_type is compatible with the claimed issue_type
    """
    if claim.matched_event_id is None:
        return False, "claim has no matched_event_id -- nothing to corroborate against"

    event = db.get(OrderEvent, claim.matched_event_id)
    if event is None:
        return False, f"matched_event_id {claim.matched_event_id} does not resolve to a real order event"

    if event.order_id != complaint.order_id:
        return False, "matched event belongs to a different order than the complaint"

    if event.item_sku != claim.item_sku:
        return False, (
            f"matched event's item_sku ({event.item_sku}) does not match "
            f"the claim's item_sku ({claim.item_sku})"
        )

    allowed_event_types = COMPATIBLE_EVENT_TYPES.get(claim.issue_type, set())
    if event.event_type not in allowed_event_types:
        return False, (
            f"event_type {event.event_type} is not compatible with issue_type "
            f"{claim.issue_type} (allowed: {sorted(allowed_event_types)})"
        )

    return True, (
        f"matched event {event.id} is on the same order, same item_sku, and "
        f"event_type {event.event_type} is compatible with {claim.issue_type}"
    )


def _get_policy_config(db: Session, key: str, default: str) -> str:
    """Reads a tunable threshold from the PolicyConfig table -- the real
    source of truth, so Trust & Safety can change it without a code deploy
    (see data-model.md). Falls back to Settings' dev default only if the
    row hasn't been seeded yet, exactly as app/core/config.py documents.
    """
    row = db.scalar(select(PolicyConfig).where(PolicyConfig.key == key))
    return row.value if row is not None else default


def _trailing_90d_usage(db: Session, customer_id: str, remediation_type: str) -> tuple[int, Decimal]:
    """How many remediations of this type, and how many total dollars, this
    customer has actually received in the trailing 90 days -- the two
    numbers the auto-approval caps are checked against.
    """
    cutoff = utcnow() - timedelta(days=90)
    rows = db.scalars(
        select(Resolution)
        .join(Claim, Resolution.claim_id == Claim.id)
        .join(Complaint, Claim.complaint_id == Complaint.id)
        .where(
            Complaint.customer_id == customer_id,
            Resolution.remediation_type == remediation_type,
            Resolution.status.in_(COUNTS_TOWARD_90D_CAP),
            Resolution.created_at >= cutoff,
        )
    ).all()
    count = len(rows)
    total = sum((r.amount for r in rows), Decimal("0"))
    return count, total


def _log_decision(
    db: Session, *, claim: Claim, complaint: Complaint, resolution: Resolution | None,
    action: str, reasoning: str,
) -> None:
    """Every approval or escalation decision gets one AuditLogEntry --
    ADR-001's whole point is that these decisions are explainable, not just
    correct. actor_type=POLICY_ENGINE marks this as a deterministic system
    decision, never a human's or the LLM's own.
    """
    db.add(
        AuditLogEntry(
            entity_type="Resolution" if resolution is not None else "Claim",
            entity_id=resolution.id if resolution is not None else claim.id,
            actor_type="POLICY_ENGINE",
            action=action,
            reasoning=reasoning,
            related_customer_id=complaint.customer_id,
            related_order_id=complaint.order_id,
        )
    )


def evaluate_claim(db: Session, claim: Claim) -> Resolution | None:
    """The Policy Engine's main entry point: decide what happens to one claim.

    Returns the Resolution it created -- status is always either
    AUTO_APPROVED or PENDING_HUMAN_APPROVAL, the only two states this
    module is allowed to set; everything after that belongs to a human or
    the not-yet-built Remediation Executor -- or None if the claim's item
    has no catalog price at all, in which case there's nothing to propose
    yet and a human has to price it manually.
    """
    complaint = db.get(Complaint, claim.complaint_id)

    corroborated, corroboration_reason = _check_corroboration(db, claim, complaint)
    claim.corroborated = corroborated

    remediation_type = REMEDIATION_TYPE_BY_ISSUE.get(claim.issue_type)
    if remediation_type is None:
        # Shouldn't happen -- the Claim Interpreter's schema validation
        # (Threat 5) is supposed to guarantee issue_type is one of the 6
        # known values before a Claim ever exists. Fails closed rather than
        # crash or guess, same principle as everywhere else in this module.
        _log_decision(
            db, claim=claim, complaint=complaint, resolution=None,
            action="ESCALATED",
            reasoning=f"Unrecognized issue_type {claim.issue_type!r} -- cannot determine remediation type.",
        )
        return None

    item = db.scalar(select(Item).where(Item.sku == claim.item_sku))
    if item is None:
        # Fails closed (same principle as Threat 5): no priced resolution
        # can be proposed at all, so this goes straight to a human rather
        # than guessing a dollar amount.
        _log_decision(
            db, claim=claim, complaint=complaint, resolution=None,
            action="ESCALATED",
            reasoning=(
                f"No catalog entry for sku {claim.item_sku} -- cannot price a resolution "
                f"automatically. (Corroboration check: {corroboration_reason})"
            ),
        )
        return None

    amount = item.unit_price

    max_count = int(
        _get_policy_config(db, "refund_auto_max_count_90d", str(settings.refund_auto_max_count_90d))
    )
    max_amount = Decimal(
        _get_policy_config(db, "refund_auto_max_amount_90d", str(settings.refund_auto_max_amount_90d))
    )
    count_90d, total_90d = _trailing_90d_usage(db, complaint.customer_id, remediation_type)

    # The concrete V1 policy rule (data-model.md): corroborated AND under
    # both the count cap and the dollar cap, trailing 90 days -- exceeding
    # either threshold, or failing corroboration, routes to a human.
    if not corroborated:
        status = "PENDING_HUMAN_APPROVAL"
        reasoning = f"Not corroborated: {corroboration_reason}. Routed to human."
    elif count_90d >= max_count:
        status = "PENDING_HUMAN_APPROVAL"
        reasoning = (
            f"Customer has {count_90d} {remediation_type} remediations in trailing 90 days "
            f"(cap: {max_count}) -- at or over count cap. Routed to human."
        )
    elif (total_90d + amount) > max_amount:
        status = "PENDING_HUMAN_APPROVAL"
        reasoning = (
            f"Customer's trailing-90-day {remediation_type} total would reach "
            f"${total_90d + amount:.2f} (cap: ${max_amount:.2f}) -- over dollar cap. Routed to human."
        )
    else:
        status = "AUTO_APPROVED"
        reasoning = (
            f"Corroborated ({corroboration_reason}). Customer at {count_90d}/{max_count} count, "
            f"${total_90d + amount:.2f}/${max_amount:.2f} trailing 90-day total -- within caps. Auto-approved."
        )

    resolution = Resolution(
        claim_id=claim.id,
        remediation_type=remediation_type,
        amount=amount,
        autonomy_tier="AUTO" if status == "AUTO_APPROVED" else "HUMAN_GATED",
        status=status,
        # completed_at stays None here -- "approved" and "completed" are
        # different moments. The Remediation Executor is what actually
        # calls Stripe/Loyalty and sets this once execution really
        # finishes; this module only ever decides, never executes.
    )
    db.add(resolution)
    db.flush()  # assigns resolution.id, needed for the audit log entry below

    _log_decision(db, claim=claim, complaint=complaint, resolution=resolution, action=status, reasoning=reasoning)

    return resolution


def evaluate_complaint(db: Session, complaint: Complaint) -> None:
    """Evaluates every claim on a complaint and rolls the results up into
    the complaint's own status: AUTO_RESOLVED only if every claim got an
    AUTO_APPROVED resolution, ESCALATED if even one claim needs a human.

    Assumes the Claim Interpreter (not yet built) has already created Claim
    rows for this complaint with issue_type/item_sku/matched_event_id set --
    this function only ever decides, never creates claims itself.
    """
    if not complaint.claims:
        # A complaint with no claims must never auto-resolve. Python's all()
        # over an empty list is True, so without this guard a complaint the
        # Claim Interpreter could not ground would be marked AUTO_RESOLVED.
        complaint.status = "ESCALATED"
        complaint.resolved_by = None
        complaint.resolved_at = None
        db.flush()
        return

    all_auto_approved = True
    for claim in complaint.claims:
        resolution = evaluate_claim(db, claim)
        if resolution is None or resolution.status != "AUTO_APPROVED":
            all_auto_approved = False

    complaint.status = "AUTO_RESOLVED" if all_auto_approved else "ESCALATED"
    complaint.resolved_by = "AGENT" if all_auto_approved else None
    complaint.resolved_at = utcnow() if all_auto_approved else None
    db.flush()

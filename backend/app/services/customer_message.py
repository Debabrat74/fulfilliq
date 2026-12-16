"""Builds the customer-facing message from REAL resolution data only.

Claude never writes this text. Dollar amounts, codes, and dates come straight
from the database rows, so the message can't drift from what actually
happened (api-contract.md, POST /v1/complaints).
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.services.remediation_executor import LOYALTY_POINTS_PER_DOLLAR
from app.services.reply_guard import SAFE_FALLBACK

ESCALATED_MESSAGE = "Thanks for flagging this — I've passed it to our team and someone will follow up shortly."
NOT_A_COMPLAINT_MESSAGE = SAFE_FALLBACK


@dataclass(frozen=True)
class RemediationSummary:
    item_name: str
    remediation_type: str
    amount: Decimal
    store_credit_code: str | None = None
    store_credit_expires: datetime | None = None


def _describe(s: RemediationSummary) -> str:
    if s.remediation_type == "REFUND":
        return f"refunded ${s.amount:.2f} for {s.item_name}"
    if s.remediation_type == "STORE_CREDIT":
        detail = f"code {s.store_credit_code}"
        if s.store_credit_expires is not None:
            detail += f", valid until {s.store_credit_expires:%Y-%m-%d}"
        return f"added ${s.amount:.2f} in store credit for {s.item_name} ({detail})"
    if s.remediation_type == "LOYALTY_POINTS":
        points = int(round(s.amount * LOYALTY_POINTS_PER_DOLLAR))
        return f"added {points} loyalty points for {s.item_name}"
    return f"processed a {s.remediation_type} for {s.item_name}"


def _join(parts: list[str]) -> str:
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def build_customer_message(complaint_status: str, summaries: list[RemediationSummary]) -> str:
    if complaint_status == "NOT_A_COMPLAINT":
        return NOT_A_COMPLAINT_MESSAGE
    if complaint_status != "AUTO_RESOLVED" or not summaries:
        return ESCALATED_MESSAGE
    return "I'm sorry about that! I've " + _join([_describe(s) for s in summaries]) + ". You'll see it shortly."

"""Checks Claude-written replies to non-complaint messages before the customer sees them.

Claude may write these replies, because no money is involved. But a reply must
never mention money or numbers, promise a refund or credit, or promise that a
person will act on the message. No ticket is created for these messages, so
such a promise would be a dead end. Any reply that fails a check is replaced
with a fixed safe reply.
"""
import re

SAFE_FALLBACK = "Glad to hear it! If something went wrong with this order, just tell me what happened."
MAX_REPLY_LENGTH = 300

_FORBIDDEN = re.compile(
    r"[\$\d]"
    r"|refund|credit|points?\b|reward|coupon|discount|code\b|voucher"
    r"|approv|team|someone|look into|follow[ -]?up|get back|escalat|agent|manager|colleague",
    re.IGNORECASE,
)


def safe_reply(candidate: str | None) -> str:
    if candidate is None:
        return SAFE_FALLBACK
    text = candidate.strip()
    if not text or len(text) > MAX_REPLY_LENGTH or _FORBIDDEN.search(text):
        return SAFE_FALLBACK
    return text

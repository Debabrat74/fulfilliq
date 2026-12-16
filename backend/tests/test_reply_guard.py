"""Tests for the reply guard (app/services/reply_guard.py).

The guard is what makes Claude-written replies safe to show: no money, no
numbers, and no promise that someone will act. These cases pin that down.
"""
import pytest

from app.services.reply_guard import SAFE_FALLBACK, safe_reply


@pytest.mark.parametrize("text", [
    "Happy to help! Anything else I can look at?",
    "You're welcome, have a great day!",
    "Glad to hear it. Tell me if anything went wrong with this order.",
])
def test_friendly_replies_pass_through(text):
    assert safe_reply(text) == text


@pytest.mark.parametrize("text", [
    "You're owed $5 back for that.",           # money and a number
    "Your order is 3 days old, glad it helped.",  # any digit
    "I've got a refund on the way for you!",     # promises money
    "Store credit is on its way, enjoy!",        # promises money
    "I'll pass this on to our team.",            # promises a person will act
    "Someone will look into it for you.",        # promises a person will act
    "Our agent will follow up soon.",            # promises a person will act
    "I'll escalate this for you.",               # promises a person will act
])
def test_replies_that_promise_money_or_follow_up_are_replaced(text):
    assert safe_reply(text) == SAFE_FALLBACK


def test_empty_missing_and_overlong_replies_fall_back():
    assert safe_reply(None) == SAFE_FALLBACK
    assert safe_reply("   ") == SAFE_FALLBACK
    assert safe_reply("a" * 301) == SAFE_FALLBACK

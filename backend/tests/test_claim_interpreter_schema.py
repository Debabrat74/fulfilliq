"""Tests for the Claim Interpreter's output schema (app/schemas/claim_interpreter.py).

Pure Pydantic tests: no database, no Claude API calls, nothing to spend money on.
These pin down exactly what counts as a valid interpretation, so a future
prompt or model change cannot quietly loosen the rules.
"""
import pytest
from pydantic import ValidationError

from app.schemas.claim_interpreter import InterpretationResult, InterpretedClaim


def _valid_claim(**overrides):
    data = {
        "item_sku": "SKU-EGGS-DOZEN",
        "issue_type": "DAMAGED",
        "matched_event_id": "evt_abc123",
        "match_confidence": 0.88,
    }
    data.update(overrides)
    return data


def test_valid_claim_is_accepted():
    claim = InterpretedClaim(**_valid_claim())
    assert claim.issue_type == "DAMAGED"
    assert claim.matched_event_id == "evt_abc123"


def test_matched_event_id_may_be_none():
    claim = InterpretedClaim(**_valid_claim(matched_event_id=None))
    assert claim.matched_event_id is None


def test_unknown_issue_type_is_rejected():
    with pytest.raises(ValidationError):
        InterpretedClaim(**_valid_claim(issue_type="RUDE_CASHIER"))


def test_confidence_above_one_is_rejected():
    with pytest.raises(ValidationError):
        InterpretedClaim(**_valid_claim(match_confidence=1.5))


def test_confidence_below_zero_is_rejected():
    with pytest.raises(ValidationError):
        InterpretedClaim(**_valid_claim(match_confidence=-0.1))


def test_empty_sku_is_rejected():
    with pytest.raises(ValidationError):
        InterpretedClaim(**_valid_claim(item_sku=""))


def test_missing_required_field_is_rejected():
    data = _valid_claim()
    del data["item_sku"]
    with pytest.raises(ValidationError):
        InterpretedClaim(**data)


def test_empty_claims_list_is_a_valid_result():
    result = InterpretationResult(claims=[])
    assert result.claims == []


def test_result_with_claims_validates_each_claim():
    result = InterpretationResult(claims=[_valid_claim(), _valid_claim(issue_type="SPOILED")])
    assert len(result.claims) == 2


def test_result_rejects_a_malformed_claim_inside_the_list():
    with pytest.raises(ValidationError):
        InterpretationResult(claims=[_valid_claim(issue_type="NOT_A_REAL_TYPE")])


def test_message_type_defaults_to_complaint():
    assert InterpretationResult(claims=[]).message_type == "COMPLAINT"


def test_unknown_message_type_is_rejected():
    with pytest.raises(ValidationError):
        InterpretationResult(message_type="SMALL_TALK", claims=[])

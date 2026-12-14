"""The mock Loyalty Platform -- per ADR-004, a genuinely separate service,
called over real HTTP, not an in-process function pretending to be one.

This is deliberately tiny: no real ledger, no delay, confirms immediately
("mock" means exactly that -- see api-contract.md Chunk 11). Run it with:

    uvicorn loyalty_service.main:app --port 8001

...from the backend/ folder, in a SEPARATE terminal window from the main
FulfillIQ app -- they're two independent services, each with their own
uvicorn process, exactly as a real microservice boundary would look.
"""
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Mock Loyalty Platform")

# In-memory idempotency store: idempotency_key -> the confirmation we gave
# out the first time. A real loyalty platform would persist this; an
# in-memory dict is fine for a mock service that only needs to survive one
# demo run. Replaying the same idempotency_key returns the SAME
# confirmation instead of crediting twice -- the one piece of real
# behavior this mock actually needs to get right (api-contract.md Chunk 11).
_confirmations: dict[str, dict] = {}


class CreditRequest(BaseModel):
    loyalty_membership_id: str
    points: int
    idempotency_key: str


class CreditResponse(BaseModel):
    external_confirmation_id: str
    status: str


@app.post("/credit", response_model=CreditResponse)
def credit(request: CreditRequest) -> CreditResponse:
    if request.idempotency_key in _confirmations:
        return _confirmations[request.idempotency_key]

    confirmation = {
        "external_confirmation_id": f"loy-conf-{request.idempotency_key[-8:]}",
        "status": "CONFIRMED",
    }
    _confirmations[request.idempotency_key] = confirmation
    return confirmation


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}

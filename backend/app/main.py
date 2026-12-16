"""FulfillIQ API entrypoint.

Boots the FastAPI app. Routes are registered from app/api/*; business
logic lives in app/services/* (Policy Engine, Remediation Executor, Claim
Interpreter) -- never written inline here. This file's only job is wiring.
"""
from fastapi import FastAPI

from app.api import auth, chat, complaints, dashboard, ops, orders, store_credit

app = FastAPI(
    title="FulfillIQ",
    description="AI-assisted resolution for ecommerce order complaints.",
    version="0.1.0",
)


@app.get("/health")
def health_check() -> dict:
    """Operational check -- NFR-3 in NFR.md, endpoint #13 in api-contract.md.

    Real dependency checks (can we reach the database, can we reach the
    mock Loyalty service) land here once those exist -- later Phase 3
    steps. For now this just confirms the app itself is up.
    """
    return {"status": "ok"}


app.include_router(store_credit.router)
app.include_router(auth.router)
app.include_router(complaints.router)
app.include_router(orders.router)
app.include_router(ops.router)
app.include_router(chat.router)
app.include_router(dashboard.router)

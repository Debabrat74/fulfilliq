# FulfillIQ Backend

A plain-terms map of the folders under `app/` — what each one is for, before
it's filled in with real code.

| Folder | What it's for |
|---|---|
| `core/` | Settings/configuration control panel — API keys, database location. Currently the only subpackage with real content (`config.py`). |
| `db/` | Code that connects to and talks with the database. |
| `models/` | The actual data tables — the 12 entities from `docs/02-architecture/data-model.md`. |
| `schemas/` | The shapes that validate incoming/outgoing data matches `docs/02-architecture/api-contract.md`. |
| `api/` | The actual endpoints — the 15 from the API contract. |
| `services/` | The real business logic: Policy Engine, Remediation Executor, Claim Interpreter. |

`app/main.py` is the entrypoint — the file that boots the app. Right now it
only exposes `GET /health`; everything else fills in over the rest of
Phase 3.

## Running it locally

```
cd backend
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Then visit `http://localhost:8000/health` — you should see `{"status":"ok"}`.

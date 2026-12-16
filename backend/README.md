# FulfillIQ Backend

## Setup

Run these from the `backend` folder, in a terminal with the virtual environment active.

```
pip install -r requirements.txt
copy .env.example .env
```

Then open `.env` and fill in the values. Set `SECRET_KEY` to a random value, using the command in the file's comment. Add your Anthropic API key and your Stripe test-mode key. Never paste real keys into a file that gets committed. `.env` is gitignored.

## Create the database

```
alembic upgrade head
python -m app.db.seed
```

The seed creates demo customers, staff accounts, three orders with Stripe test payments, and one escalated complaint for the agent queue. It prints the demo login details when it finishes.

## Run the app

Use two terminals, both started from the `backend` folder.

```
uvicorn app.main:app --reload
```

```
uvicorn loyalty_service.main:app --port 8001
```

Then open:

- `http://localhost:8000/chat`: the customer chat page
- `http://localhost:8000/dashboard`: the Trust and Safety dashboard (admin login)
- `http://localhost:8000/docs`: the API documentation, where every endpoint can be tried

`--reload` picks up code changes on save, so the server doesn't need restarting after an edit.

## Run the tests

```
python -m pytest tests/ -v
```

The tests use an in-memory database and a fake AI client, so they cost nothing and make no real calls.

## Check the real AI (costs a few cents)

```
python -m scripts.check_claim_interpreter_live
```

This sends a sample complaint to the live Claude API and prints the structured claims it returns.

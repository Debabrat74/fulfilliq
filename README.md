# FulfillIQ

An AI chat agent that resolves grocery order complaints from start to finish. A customer describes what went wrong, the system checks that claim against the order record, and then either issues a refund, store credit, or loyalty points, or hands the case to a human agent with a clear summary.

This is a product management portfolio project. It is built around one question: how much of a complaint can an AI resolve on its own, and what safeguards keep it from paying out money it shouldn't?

## The problem

When a customer gets a damaged or missing item, they usually wait on hold or chat with an agent. Most of these cases are simple and could be settled in minutes. But letting an AI approve payouts is risky, since a wrong approval costs real money and can be exploited. FulfillIQ tries to resolve the clear cases automatically and escalate anything unclear to a person, with a record of why.

## How it works

1. The customer picks an order and describes the problem in plain language.
2. The Claim Interpreter (Claude, the only AI component) turns the message into structured claims: which item, what kind of issue, and which recorded order event it matches.
3. The Policy Engine applies deterministic rules, not AI, to decide. It checks that a claim is corroborated by an actual order event, and that the customer is within frequency and amount limits.
4. The Remediation Executor carries out approved actions: a refund through Stripe (test mode), a store credit code with a QR code, or loyalty points through a mock loyalty service.
5. The customer gets a plain-language outcome. Anything uncertain goes to a CS agent queue, where a human approves or rejects it.

## Safety design

The AI never moves money. It only proposes claims. Rules decide, and a separate executor acts.

An automatic approval requires a matching order event, such as a damage record at pick time. If the AI's output is malformed, empty, or the API fails, the complaint is escalated, not approved. Every decision is written to an audit log. Human decisions can be made only once, so a double click can't pay out twice.

Customer-facing AI replies pass through a reply guard before they're shown. A reply that mentions money or numbers, or promises that someone will follow up, is replaced with a fixed safe message. The full set of threats and how each one is handled is in `docs/02-architecture/threat-model.md`.

## What's built

- A customer chat page at `/chat`: log in, pick a recent order, describe the problem.
- The complaint pipeline, from interpretation through policy checks to payout.
- A CS agent queue with approve and reject actions.
- A Trust and Safety dashboard at `/dashboard` (admin only for now) with the three PRD success metrics, an audit log, and a way to flag an auto-approval as a false positive.
- Over 100 automated tests covering the policy rules, the security checks, and the API.

## What's not built yet

- Stripe key isolation. The threat model asks that only the Remediation Executor can reach the Stripe key. The app is still one process, so this is a known gap until the executor runs in its own container.
- A Trust and Safety login role. For now the dashboard is admin-only.
- Endpoints for tuning the auto-approval limits without a code change.
- Login rate limiting.
- Retry for refunds that fail at Stripe.
- Claims with no catalog price can't yet be closed through the agent queue.
- Real baselines. There's no access to real call-center wait times, so any comparison against them would be labeled as an assumption.

## Live site

https://fulfilliq.atarbabed.cloud

The customer chat is at `/chat`. The Trust and Safety dashboard is at `/dashboard` and is admin-only. The app runs in Docker on a VPS, behind Traefik, which handles HTTPS. Postgres runs inside Docker and isn't exposed to the internet. A nightly backup keeps 7 days, and a restore from it has been tested. The deployment files are in `infra/`.

## Tech

FastAPI, SQLAlchemy, Alembic, SQLite for development (Postgres planned for production), Pydantic, Stripe in test mode, the Anthropic API with Claude Haiku 5.5, and pytest.

## Documentation

- `docs/01-product/PRD.md`: problem, solution, personas, scope, success metrics.
- `docs/02-architecture/`: API contract, data model, threat model, component diagrams.
- `docs/02-architecture/adrs/`: the four architecture decisions and why they were made.
- `docs/00-lessons/LESSONS.md`: a running log of what was learned while building this, for both engineering and product.

## Running it locally

See `backend/README.md`.

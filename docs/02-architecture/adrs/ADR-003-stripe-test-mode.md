# ADR-003: Stripe in Test Mode for Refunds (Not a Faked Payment Gateway)

**Status:** Accepted
**Date:** 2026-12-03
**Phase:** 2 — Architecture

## Context

The Remediation Executor needs to actually issue refunds when a claim's remediation type
is `REFUND`. Two options were available: fake the whole thing (an in-process function that
simply marks a refund "done" with no real payment system involved), or integrate with a
real payment provider's test/sandbox mode.

## Decision

Integrate with Stripe in test mode — real API calls against Stripe's own sandbox, using
fake money and fake payment methods, but otherwise the genuine Stripe refund flow.

## Alternatives considered

- **Fake refund function.** Fastest to build, zero integration surface. Rejected for the
  same reason the mock Loyalty service was built as a real separate service rather than an
  in-process stand-in (see `system-integrations.md`): a fake function teaches nothing about
  what actually makes refunds hard in practice — idempotency (so a retried request after a
  network failure doesn't double-refund someone), asynchronous confirmation, and handling a
  declined or failed refund. Those are the real engineering lessons this project exists to
  capture.

## Consequences

**Positive:** Real integration code — API keys, an idempotency key on every refund request,
and handling Stripe's actual success/failure responses — rather than a two-line stub that
always succeeds. This is the one component in the system that most directly maps to "money
actually moved," so it's worth building with the same rigor a production system would need,
even though the money itself is fake.

**Negative / trade-offs:** More to build and more that can go wrong than a stub would be —
API credentials to manage (never committed to the repo), and refund failure handling that
has to be designed for, not assumed away. Stripe's test mode fully removes financial risk,
but not integration complexity.

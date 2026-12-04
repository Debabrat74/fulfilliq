# ADR-004: Mock Loyalty Platform as a Separate Containerized Service

**Status:** Accepted
**Date:** 2026-12-03
**Phase:** 2 — Architecture

## Context

The Remediation Executor needs to credit loyalty points when a claim's remediation type is
`LOYALTY_POINTS`. There is no real Kroger loyalty system available to integrate with for
this project, so it needs to be simulated. Two options were available: a small in-process
Python function that pretends to be an external call and returns a fake confirmation, or a
genuinely separate, containerized service that FulfillIQ calls over real HTTP.

## Decision

Build the mock Loyalty Platform as its own small, separate containerized service, called
over real HTTP (the `POST /credit` endpoint documented in `api-contract.md`), not as an
in-process function.

## Alternatives considered

- **In-process function (Option B).** Faster to build — no second service, no extra
  container, no network call to reason about. Rejected because `system-integrations.md`
  and `component-diagram.md` already depict the Loyalty Platform as an external system
  FulfillIQ talks to; an in-process function pretending to be that would make those
  diagrams dishonest about what the code actually does. This mirrors the same reasoning
  behind using real Stripe test-mode calls (ADR-003) instead of a faked refund function.

## Consequences

**Positive:** The architecture diagrams stay truthful — what they show is what the code
does. It's also hands-on practice for a pattern that shows up constantly in real systems:
calling an internal service across a network boundary, with its own small API contract and
its own idempotency handling (replaying the same `idempotency_key` returns the original
confirmation rather than crediting twice), rather than a plain function call within one
process.

**Negative / trade-offs:** One more container to build, run, and keep alive in both local
development and the eventual VPS deployment — another moving part in docker-compose, and
another thing that can fail to start or fail to respond. This is accepted as a deliberate
cost in exchange for architectural honesty and the integration-pattern practice, consistent
with the rest of this project's choices (ADR-002, ADR-003).

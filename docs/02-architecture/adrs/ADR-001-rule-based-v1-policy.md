# ADR-001: Rule-Based, Deterministic Policy Engine for V1 (No ML Fraud Scoring)

**Status:** Accepted
**Date:** 2026-12-03
**Phase:** 2 — Architecture

## Context

Something has to decide whether a customer's claim gets auto-approved for a remediation
or escalated to a human. Two broad approaches were available: fixed, deterministic rules
(a trailing 90-day count cap, a trailing 90-day dollar cap, and whether the claim is
corroborated by real order-event data), or a machine-learning model that scores how
trustworthy a claim looks and approves above some probability threshold.

## Decision

Use fixed, deterministic rules for V1. No ML model is involved in the approval decision.

## Alternatives considered

- **ML-based fraud/trust scoring.** Could in principle catch subtler patterns a fixed
  threshold misses. Rejected for V1 because there is no real historical, labeled dataset
  of confirmed-fraudulent vs. confirmed-legitimate claims to train or validate such a model
  against, and because a probability score is far harder to explain to a customer, Trust &
  Safety, or an auditor than a rule that either fired or didn't. Named explicitly as V2
  work in the PRD rather than solved now.

## Consequences

**Positive:** Every approval or escalation decision is fully explainable — the exact rule
and the exact number that triggered it can always be pointed to, which keeps the system
auditable by design rather than by afterthought. This also keeps the Policy Engine simple,
testable, and tunable by Trust & Safety via `PolicyConfig` without needing a model retrain
or a code deploy.

**Negative / trade-offs:** The rules are blunt by nature — they can't learn or adapt to
fraud patterns more subtle than "too many claims" or "too much dollar value" in a trailing
window, and a bad actor who stays just under both caps is invisible to this system. This
gap is accepted for V1 and explicitly deferred as V2 work (ML-based fraud scoring) once
real labeled data exists to build and validate one.

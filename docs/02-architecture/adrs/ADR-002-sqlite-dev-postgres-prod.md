# ADR-002: SQLite for Development, PostgreSQL for Production

**Status:** Accepted
**Date:** 2026-12-03
**Phase:** 2 — Architecture

## Context

FulfillIQ needs a database for local development while building and testing, and a
database for the real deployment on the Hostinger VPS. The same database could be used in
both places, or a different one could be used per environment.

At this project's actual scale — a portfolio demo, not a high-traffic production app —
there is no real concurrent-write load that would technically force this choice either way.
SQLite's main limitation (handling many simultaneous writers) is not a real constraint here.

## Decision

Use SQLite for local development, and PostgreSQL for the production deployment on the VPS.

## Alternatives considered

- **SQLite everywhere.** Simplest possible path — nothing to install or manage, zero
  operational surface. Rejected because it skips real hands-on experience with running a
  production database service, which is one of the explicit goals of this project
  (engineering literacy for an AI PM, not just a working demo).
- **PostgreSQL everywhere, including local dev.** Would remove the dev/prod parity
  question entirely, but adds setup friction to local development (a running Postgres
  instance instead of a single file) for no real benefit — the single-developer, iterate-
  fast nature of local dev is exactly where SQLite's simplicity is a genuine advantage.

## Consequences

**Positive:** Real, hands-on experience with a production-grade database — connection
strings and credentials, running migrations against a live server, and a proper
backup/restore strategy — all of which are legitimate talking points for engineering
conversations. Local development stays fast and zero-setup (SQLite is just a file).

**Negative / trade-offs:** Two environments to keep in sync — some SQL behavior differs
between SQLite and Postgres, so application code needs to avoid SQLite-specific quirks.
Phase 4 now has real additional work: installing and securing PostgreSQL on a VPS that's
also shared with an existing n8n instance, and establishing a backup strategy for it (flagged
already, since Hostinger's own managed backups aren't active). That said, the n8n instance
on this VPS is a personal/home project, not a production dependency — it can be deactivated
if it turns out to meaningfully compete with FulfillIQ for the box's limited resources
(1 vCPU / 4GB RAM), which gives Phase 4 capacity planning more flexibility than if n8n were
something that had to stay running no matter what.

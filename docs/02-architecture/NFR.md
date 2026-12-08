# FulfillIQ — Non-Functional Requirements (NFRs)

**Phase:** 2 — Architecture
**Scope:** How well FulfillIQ needs to perform, not what it does (the PRD covers that).
Kept deliberately scoped to this project's real constraints — a single-developer
portfolio project on a shared 1-vCPU/4GB VPS — rather than enterprise-grade targets that
wouldn't make sense at this scale.

## NFR-1: Capacity & Resource Footprint

**Target:** The system should comfortably support at least 5 concurrent users with no
noticeable slowdown — generous headroom above what a solo demo or an interview walkthrough
actually needs, while staying honestly scoped to what a 1 vCPU / 4GB box can deliver.

**Planning estimate for memory footprint** (not a benchmark — see caveat below):

| Component | Estimated RAM |
|---|---|
| FastAPI app (main backend) | ~150 MB |
| PostgreSQL (small-workload config) | ~256 MB |
| Mock Loyalty service (small container) | ~80 MB |
| Docker overhead (base images, networking) | ~200 MB |
| **FulfillIQ total** | **~700 MB** |
| n8n (if left running) | ~250–300 MB |
| OS + everything else | ~400 MB |
| **Grand total** | **~1.3–1.4 GB** |

That leaves roughly 2.5GB+ free out of 4GB on paper — meaning n8n likely does **not** need
to be deactivated under normal conditions, though it's useful to know it can be if needed,
since it's a personal project rather than a production dependency (see ADR-002).

**Important caveat — this is an assumption, not a measurement.** These numbers are
reasonable ballpark figures based on general knowledge of how these specific technologies
typically behave in small, lightweight configurations — not a cited industry standard and
not something actually measured for this project. Real memory usage depends on
configuration and data volume in ways a planning estimate can't capture.

**Validation step for Phase 4:** once the real containers are running on the VPS, run
`docker stats` against each one and compare actual usage to this table. Treat this table as
superseded by that measurement, not the other way around — a pre-deployment capacity
estimate should always be verified against reality once reality is available, rather than
carried through the rest of the project unchecked.

## NFR-2: Performance & Response Time

Since the whole complaint pipeline runs synchronously in one HTTP call (per
`api-contract.md`), the dominant cost is the Claude API call itself — everything else
(database reads, the mock Loyalty call, Stripe in test mode) is fast by comparison. Same
honest framing as NFR-1: these are estimates to validate once real Claude API calls are
being timed in Phase 3, not guaranteed numbers.

| Endpoint / action | Target |
|---|---|
| `POST /v1/complaints` (full pipeline) | median < 3s, p95 < 6s — bounded mostly by Claude API response time, which varies |
| Simple reads (`GET /v1/orders/recent`, ops queue, dashboard metrics) | < 500ms — plain database queries, no LLM call involved |
| Approve/reject actions | < 2s — includes a real Stripe/Loyalty call, but both are fast test/mock endpoints |

**Validation step for Phase 3:** once real code is hitting the real Claude API, these
targets get checked against actual measured latency, and this table gets updated to reflect
what's true rather than what was estimated — same discipline as NFR-1.

## NFR-3: Availability

**Target:** best-effort availability — no formal uptime guarantee, since anything resembling
an enterprise SLA (99.9% and the like) would be dishonest at this project's scale. The real
requirement is narrower and more useful: the system needs to be reliably up *when it's
actually needed* — before a scheduled demo or an interview walkthrough — which is a
deployment/runbook concern for Phase 4 more than an architecture-time one.

**What this drives concretely:** a `GET /health` endpoint (added to `api-contract.md`),
checking that the app can reach its database and the mock Loyalty service. This gives a
fast, explicit way to confirm "yes, it's actually up" before walking into a demo, rather
than finding out live that something's down.

## NFR-4: Backup & Recovery

**Context:** Hostinger's own managed backups for this VPS aren't active, and real data
(orders, complaints, resolutions, the audit log) lives in Postgres there — so "what happens
if that disk dies or gets corrupted" needs an actual answer, even at this project's scale.

**Target:** a simple, automated nightly backup — a cron job running `pg_dump`, compressed,
keeping the last 7 days locally on the VPS. Given this is a portfolio project rather than a
real business, losing a few days of demo data in a worst case is an inconvenience, not a
catastrophe — so the bar is "a reasonable, automated safety net exists and has been proven
to actually restore," not "zero data loss, ever," which would be overbuilding for what's
genuinely at stake here.

**Validation step for Phase 4:** actually restore from a backup at least once, rather than
just trusting the cron job runs. An untested backup is really just an assumption wearing a
backup's clothes — same discipline as NFR-1's "verify, don't just estimate."

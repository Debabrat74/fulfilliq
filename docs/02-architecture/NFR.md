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

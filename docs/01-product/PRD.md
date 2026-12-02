# FulfillIQ — Product Requirements Document

**Status:** Draft v0.1 (Phase 1 — Product)
**Author:** Deb — Ecommerce PM (Order Lifecycle Orchestration & Fulfillment Aggregation)
**Last updated:** 2026-11-24

---

## 1. Problem Statement

Customers who receive bad substitutions, duplicate or incorrect items, or damaged/spoiled
goods from an ecommerce grocery order today have to call or chat with customer support to
get made right. That channel has finite human bandwidth, which means long wait times and
inconsistent resolutions depending on who picks up the case. This erodes customer trust and
drives avoidable support cost and churn.

## 2. Proposed Solution

An AI chat agent ("Resolution Agent") that handles first-line resolution of order-issue
complaints:

1. The customer describes the issue in chat.
2. The agent retrieves the customer's recent order and the specific item in question from
   the unified, cross-channel order timeline (the order-aggregation layer this product is
   built on, consolidating signals across BOPIS, ship-from-DC, ship-from-store, and
   third-party delivery).
3. The agent runs algorithmic checks against that order/fulfillment data — not just the
   customer's claim — to determine fault and eligibility (see §5, V1 Scope).
4. When confident, it resolves the case instantly via one of three remediation paths:
   loyalty points, store credit (QR/barcode redemption), or a refund.
5. When it is **not** confident — ambiguous fault, high dollar value, or a pattern that
   looks like abuse — it hands the case to a human agent through the standard escalation
   process, with the gathered context attached so the human isn't starting cold.

## 3. Personas

| Persona | Need |
|---|---|
| **Customer** | Fast, fair resolution of an order issue without having to wait on hold. |
| **CS / Ops Agent** | Receives only the cases the agent couldn't confidently resolve, with full context already gathered, so escalations are higher-value work, not first-line triage. |
| **Trust & Safety / Fraud & Ops** | Visibility into what the agent is auto-approving, so abuse patterns or bad decisions are caught before they become a trend, and policy thresholds can be tuned over time. |

## 4. Why Trust Requires an Algorithm, Not Just a Dashboard

A naive version of this product would just show Trust & Safety "every case the agent
handled." That isn't a real requirement — it doesn't tell them *what to look at*. Two
mechanisms are required instead:

- **Per-claim corroboration check:** a claim is only auto-approved if it is corroborated by
  an actual event already present in the order's cross-channel timeline (e.g. a substitution
  event, a short-pick flag, a late-delivery timestamp, a DC weight/quantity mismatch). A
  claim with no matching signal in the data is not proof of fraud, but it is a reason to
  route to a human instead of auto-approving.
- **Cross-claim pattern detection:** signals tracked per customer over a rolling window —
  claim frequency, cumulative dollar amount auto-approved, repeated claims on the same item
  category, and multiple accounts sharing an address/payment method with similar claims.

## 5. V1 Scope (MVP) — Rule-Based

V1 is deliberately **deterministic and rule-based**, not ML-based, so that every auto-approval
decision is simple, explainable, and auditable:

- **Frequency + dollar cap (concrete V1 rule):** a claim auto-approves only if, looking
  back over a trailing **90-day window**, the customer is under **6 total remediations**
  of that type **and** under **$300 total remediated** of that type. Exceeding *either*
  threshold routes to a human, regardless of corroboration. These are real configured
  values (`PolicyConfig` keys, e.g. `refund_auto_max_count_90d` = 6,
  `refund_auto_max_amount_90d` = 300 — see Phase 2's data model), not hardcoded, so
  Trust & Safety can tune them without a code deploy.
- **Corroboration check:** the claimed issue must match a real event in the order's unified
  timeline; uncorroborated claims route to a human.

Three remediation types, with autonomy tiered by financial reversibility/risk. **For V1,
all three share the identical 6-count / $300 cap above** — a deliberate simplification;
giving loyalty points and store credit their own, likely looser, caps (since they're
lower-stakes and reversible) is named as a V2 refinement rather than solved now:

| Remediation | Mechanism | Autonomy |
|---|---|---|
| Loyalty points | Ledger credit to the membership ID | Fully autonomous within the shared policy cap |
| Store credit | Signed single-use code, QR/barcode redemption | Fully autonomous within the shared policy cap |
| Refund | Stripe (test-mode) refund against the original payment intent, idempotency-keyed | Agent recommends; human-gated above the shared cap, since this is the one irreversible, real-money path |

V1 also fixes **which remediation type applies to which issue** deterministically, rather
than offering the customer a choice (that's named as V2 work too):

| issue_type | remediation_type | Why |
|---|---|---|
| DAMAGED | Refund | No usable item received — real monetary loss |
| SPOILED | Refund | Same reasoning |
| MISSING_ITEM | Refund | Paid for something never received at all |
| DUPLICATE | Refund | A billing error (overcharge), not a quality issue |
| WRONG_ITEM | Store credit | Received something, just not what was ordered |
| BAD_SUBSTITUTION | Loyalty points | Lowest-severity case; points feel proportionate |

### Out of scope for V1 (explicitly deferred)

- **V2 — ML-based anomaly/fraud scoring.** A statistical model that scores behavior patterns
  across a customer's full history, rather than fixed thresholds. Named here deliberately so
  the limits of V1's rule-based approach are explicit rather than implied.
- **V2 — per-remediation-type caps.** Loyalty points and store credit sharing the exact
  same 6-count/$300 cap as refund is a V1 simplification, not a belief that they carry
  equal risk.
- **V2 — customer choice of remediation type.** V1 assigns remediation type deterministically
  from `issue_type` (table above); letting the customer choose among eligible options is
  deferred.
- A customer-facing order-tracking UI beyond what's needed to demo the complaint flow.
- Real payment processing (refunds run against Stripe test mode only — see ADR in Phase 2).

## 6. Success Metrics

1. **Deflection rate** — % of eligible complaints resolved by the agent without a human.
2. **Time-to-resolution** — minutes from complaint submission to resolution (points
   credited, credit code issued, or refund processed — or, for escalated cases, when the
   human closes it out), vs. today's call/chat **wait-and-handle** baseline: queue/hold
   **wait** time plus the agent's **handle** time once connected, added together into one
   total.
3. **False-approval rate** — auto-approved claims later found ineligible or fraudulent
   (caught via the corroboration check or human audit), to ensure deflection isn't being
   bought at the cost of being gamed.

*(Customer satisfaction on resolved cases is a metric worth tracking in real production, but
is not used as a headline demo metric here, since it isn't honestly measurable without real
users.)*

> **Measurement note:** this project has no access to Kroger's actual call/chat
> wait-and-handle times. The "today's baseline" comparison will be presented in the demo
> and case study as a clearly labeled **assumption** (e.g. "assuming a typical N-minute
> wait-and-handle baseline"), not as a measured or sourced fact. The metric that *is*
> honestly measurable from the demo itself is the AI agent's own resolution time, split
> out separately for auto-resolved vs. escalated-to-human cases.

## 7. Open Questions for Phase 2 (Architecture) — resolved

All three were resolved during the Phase 2 data-model work rather than staying open:

- ~~Exact dollar thresholds for the auto-approval caps~~ → resolved: 6 count / $300 per
  90 days, shared across all three remediation types for V1 (see §5 above).
- ~~How the corroboration check queries the unified order timeline~~ → resolved:
  `Claim.matched_event_id` references `OrderEvent.id` directly
  (`docs/02-architecture/data-model.md`).
- ~~Where policy thresholds live so Trust & Safety can tune them without a code deploy~~ →
  resolved: the `PolicyConfig` table, with every change captured in `AuditLogEntry`
  (`before_state`/`after_state`).

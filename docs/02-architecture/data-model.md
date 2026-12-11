# FulfillIQ — Data Model (ERD)

**Phase:** 2 — Architecture (13th table, Chunk 0, added during Phase 3 implementation --
see its own note below)
**Diagram type:** Entity-relationship model, split into four chunks for readability. Source
files: `erd-chunk0.mmd`, `erd-chunk1.mmd`, `erd-chunk2.mmd`, `erd-chunk3.mmd`; rendered SVGs
alongside each.

All primary keys use **prefixed string IDs** (e.g. `cust_4f8a2c91b3d7`), not plain integers —
generated as `f"{prefix}_{uuid4().hex[:12]}"` in application code. This makes every ID
self-describing at a glance (obviously a customer, an order, a claim, etc.) without needing
to know which table it came from, and removes any ambiguity between tables that would
otherwise all just say `id`.

## Chunk 0 — Item catalog (added in Phase 3, not part of the original 12)

```mermaid
erDiagram
    ITEM ||--o| ITEM : "commonly substituted with"

    ITEM {
        string id PK "itm_<12 hex chars>"
        string sku UK "matched by value against OrderEvent.item_sku / Claim.item_sku -- not a hard FK"
        string name
        decimal unit_price
        boolean is_perishable
        string commonly_substituted_with FK "references ITEM.sku, nullable -- most items have none"
    }
```

**Why this table exists, and why it wasn't here from the start:** while building the
Policy Engine in Phase 3, it became clear this data model had no way to answer "how many
dollars does this resolution refund?" -- `Order.total_amount` is only the whole order's
total, and no table stored a per-item price. Rather than inventing a flat dollar amount per
`issue_type` (the same refund regardless of whether the item was a $2 apple or a $50
steak -- simple, but economically meaningless, and hard to defend if anyone asked how the
number was chosen), this table gives every item a real mock price, looked up by `sku`.

`sku` is matched by *value* against the `item_sku` columns on `OrderEvent` and `Claim` --
deliberately not a hard foreign key. Those two columns were designed in Phase 2, before
this table existed, to hold whatever SKU string a channel system reports (see Chunk 1's
note on `OrderEvent.event_payload`); retrofitting a real FK onto them for a table that's
reference/lookup data, not part of the order timeline itself, wasn't worth the coupling.
This is the same looser-reference pattern Chunk 3 already uses for
`AuditLogEntry.entity_type`/`entity_id`.

Seeded with 20 items (10 perishable, 10 non-perishable) and two realistic substitution
pairings (`SKU-MILK-2PCT` ↔ `SKU-MILK-SKIM`, `SKU-CEREAL-BOX` ↔ `SKU-GRANOLA-BAR`) --
most items have no substitution pairing at all, which is the normal case.

## Chunk 1 — Core order & aggregation

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--o{ ORDER_EVENT : "generates"

    CUSTOMER {
        string id PK "cust_&lt;12 hex chars&gt;"
        string loyalty_membership_id
        string email
        datetime created_at
    }
    ORDER {
        string id PK "ord_&lt;12 hex chars&gt;"
        string order_number
        string customer_id FK "references CUSTOMER.id"
        string channel "BOPIS / SHIP_FROM_DC / SHIP_FROM_STORE / THIRD_PARTY_DELIVERY"
        string status
        datetime promised_at
        decimal total_amount
        datetime created_at
        datetime updated_at
    }
    ORDER_EVENT {
        string id PK "evt_&lt;12 hex chars&gt;"
        string order_id FK "references ORDER.id"
        string event_type "e.g. SUBSTITUTED, SHORT_PICKED, DAMAGED_AT_PICK, DELIVERED, COLD_CHAIN_BREACH"
        string item_sku
        json event_payload
        datetime occurred_at
        string source_system
    }
```

`channel` is deliberately a single field on `Order`, not on `OrderEvent` — a simplification
for this project's scale. Each order is treated as having one originating fulfillment
channel, rather than modeling a single order splitting across multiple channels
mid-lifecycle. `OrderEvent.event_payload` is a flexible JSON blob for whatever shape each
channel system sends; `event_type` and `item_sku` are the normalized fields the Policy
Engine and Claim Interpreter actually query against.

## Chunk 2 — Complaint, claim, and resolution

```mermaid
erDiagram
    COMPLAINT ||--o{ CLAIM : "decomposes into"
    CLAIM ||--o| RESOLUTION : "resolves to"

    COMPLAINT {
        string id PK "cmp_&lt;12 hex chars&gt;"
        string order_id FK "references ORDER.id"
        string customer_id FK "references CUSTOMER.id (denormalized)"
        text raw_text
        datetime submitted_at "start the clock"
        string status "PENDING / AUTO_RESOLVED / ESCALATED / HUMAN_RESOLVED"
        string resolved_by "AGENT / HUMAN, null until resolved"
        datetime resolved_at "stop the clock"
    }
    CLAIM {
        string id PK "clm_&lt;12 hex chars&gt;"
        string complaint_id FK "references COMPLAINT.id"
        string item_sku
        string issue_type "DAMAGED / SPOILED / WRONG_ITEM / MISSING_ITEM / BAD_SUBSTITUTION / DUPLICATE"
        string matched_event_id FK "references ORDER_EVENT.id, nullable"
        float match_confidence "from Claim Interpreter, nullable"
        boolean corroborated "Policy Engine's deterministic yes/no"
    }
    RESOLUTION {
        string id PK "res_&lt;12 hex chars&gt;"
        string claim_id FK "references CLAIM.id"
        string remediation_type "LOYALTY_POINTS / STORE_CREDIT / REFUND"
        decimal amount
        string autonomy_tier "AUTO / CAPPED_AUTO / HUMAN_GATED"
        string status "AUTO_APPROVED / PENDING_HUMAN_APPROVAL / APPROVED_BY_HUMAN / REJECTED / COMPLETED / FAILED"
        string approved_by FK "references USER.id, nullable"
        boolean flagged_false_positive "set during Trust and Safety audit"
        string flagged_by FK "references USER.id, nullable"
        datetime created_at
        datetime completed_at "actual stop-the-clock timestamp"
    }
```

`Complaint.customer_id` is a deliberate denormalization — reachable via `Order` too, but
kept directly on `Complaint` so the 90-day frequency query doesn't need a join every time.
One complaint can decompose into multiple claims (e.g. one chat message describing two
separate item problems); each claim resolves to at most one resolution (0-or-1 — kept
simple for V1, no support yet for a human overturning and re-resolving the same claim).

**Which remediation type applies to which issue (deterministic, V1):**

| issue_type | remediation_type | Why |
|---|---|---|
| DAMAGED | Refund | No usable item received — real monetary loss |
| SPOILED | Refund | Same reasoning |
| MISSING_ITEM | Refund | Paid for something never received at all |
| DUPLICATE | Refund | A billing error (overcharge), not a quality issue |
| WRONG_ITEM | Store credit | Received something, just not what was ordered |
| BAD_SUBSTITUTION | Loyalty points | Lowest-severity case; points feel proportionate |

**What "corroborated" actually checks (added via threat modeling, Threat 3 in
`threat-model.md`):** `Claim.corroborated` is not just "does `matched_event_id` resolve to
a real row." A hallucinated match can reference a real `OrderEvent` that's still the wrong
one, so the Policy Engine's check is a three-part grounding check, entirely in deterministic
code: (1) the referenced event belongs to the same order as the complaint, (2) the event's
`item_sku` matches the claim's `item_sku`, and (3) the event's `event_type` is compatible
with the claim's `issue_type` via a small fixed mapping (e.g. `DAMAGED`/`SPOILED` only
corroborate against `DAMAGED_AT_PICK` or `COLD_CHAIN_BREACH` events; `WRONG_ITEM`/
`DUPLICATE` only against `SUBSTITUTED` or `SHORT_PICKED`). The LLM's own `match_confidence`
is never a substitute for this check — it's informational only, never load-bearing.

Letting the customer choose their own remediation type instead is named as V2 work — V1
keeps this deterministic so the whole pipeline stays auditable with no added schema.

## Chunk 3 — Remediation detail, audit, config, and users

```mermaid
erDiagram
    USER ||--o{ POLICY_CONFIG : "updates"
    USER ||--o{ AUDIT_LOG_ENTRY : "performs (when actor_type = HUMAN_USER)"

    USER {
        string id PK "usr_&lt;12 hex chars&gt;"
        string email
        string role "CS_AGENT / TRUST_SAFETY / ADMIN"
        string auth_ref "hashed password or SSO reference"
        datetime created_at
    }
    STORE_CREDIT_REDEMPTION {
        string id PK "scr_&lt;12 hex chars&gt;"
        string resolution_id FK "references RESOLUTION.id"
        string code "signed, single-use redemption code"
        string qr_data
        datetime expires_at
        datetime redeemed_at "nullable"
    }
    REFUND_REQUEST {
        string id PK "rfd_&lt;12 hex chars&gt;"
        string resolution_id FK "references RESOLUTION.id"
        string stripe_payment_intent_id
        string stripe_refund_id "nullable until confirmed"
        string idempotency_key
        string status "PENDING / CONFIRMED / FAILED"
        datetime requested_at
        datetime confirmed_at "nullable"
    }
    LOYALTY_CREDIT_LOG {
        string id PK "loy_&lt;12 hex chars&gt;"
        string resolution_id FK "references RESOLUTION.id"
        int points_requested
        string external_confirmation_id "nullable until confirmed"
        datetime requested_at
        datetime confirmed_at "nullable"
    }
    AUDIT_LOG_ENTRY {
        string id PK "aud_&lt;12 hex chars&gt;"
        string entity_type "e.g. Resolution, PolicyConfig (polymorphic)"
        string entity_id "id of the referenced row"
        string actor_type "AI_AGENT / POLICY_ENGINE / HUMAN_USER / SYSTEM"
        string actor_id FK "references USER.id, nullable"
        string action "e.g. AUTO_APPROVED, ESCALATED, FLAGGED_FALSE_POSITIVE"
        text reasoning "why this decision was made"
        json before_state "nullable, for config changes"
        json after_state "nullable, for config changes"
        string related_customer_id FK "references CUSTOMER.id, denormalized"
        string related_order_id FK "references ORDER.id, denormalized"
        datetime occurred_at
    }
    POLICY_CONFIG {
        string id PK "cfg_&lt;12 hex chars&gt;"
        string key "e.g. refund_auto_max_count_90d=6, refund_auto_max_amount_90d=300 (shared by all 3 remediation types in V1), complaint_rate_limit_per_day=10 (threat-model.md, Threat 6)"
        string value
        string updated_by FK "references USER.id"
        datetime updated_at
    }
```

`StoreCreditRedemption`, `RefundRequest`, and `LoyaltyCreditLog` each reference
`Resolution.id`, but only one of the three ever gets a row per resolution — whichever one
matches that resolution's `remediation_type`. `AuditLogEntry.entity_type`/`entity_id` is a
deliberate polymorphic reference (not a hard foreign key to one table) so a single audit
log can describe actions against any entity type, at the cost of the database not being
able to enforce that the reference is valid on its own.

## The concrete V1 policy rule

A claim auto-approves only if, over a trailing **90-day window**, the customer is under
**6 total remediations** of that type **and** under **$300 total remediated** of that
type — exceeding *either* threshold routes to a human, regardless of corroboration. **For
V1, all three remediation types (loyalty points, store credit, refund) share this identical
cap** — a deliberate simplification. Giving loyalty points and store credit their own
(likely looser, since they're lower-stakes and reversible — see the Phase 1 lessons entry
on autonomy tiers) caps is named as V2 work rather than solved now. These are real
`PolicyConfig` rows (`refund_auto_max_count_90d` = 6, `refund_auto_max_amount_90d` = 300),
not hardcoded constants, so Trust & Safety can tune them without a code deploy — and every
change is captured in `AuditLogEntry` via `before_state`/`after_state`.

## Open questions from the PRD, resolved here

- ~~Exact dollar thresholds for the auto-approval caps~~ → 6 count / $300 per 90 days,
  shared across all three remediation types for V1 (above).
- ~~How the corroboration check queries the unified order timeline~~ →
  `Claim.matched_event_id` references `OrderEvent.id` directly.
- ~~Where policy thresholds live so Trust & Safety can tune them without a code deploy~~ →
  the `PolicyConfig` table.

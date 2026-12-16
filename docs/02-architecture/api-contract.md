# FulfillIQ — API Contract

**Phase:** 2 — Architecture
**Scope:** Complete — customer-facing, CS/Ops-facing, Trust & Safety/dashboard, and
system-to-system endpoints.

**Correction made while drafting chunk 3:** chunk 1's `POST /v1/complaints` response
originally omitted the store-credit redemption code/QR data from the resolution object —
caught and patched below (the `store_credit` block on a `STORE_CREDIT` resolution) while
designing the dashboard/system-to-system endpoints and realizing the customer had no way to
actually use a store-credit remediation as originally specified.

All endpoints are versioned under `/v1`. Authentication for customer-facing endpoints is
**session-based** — the backend already knows the authenticated `customer_id` from the
session; the customer never supplies their own customer ID directly.

## Quick reference

| Who | Endpoint | What it's for |
|---|---|---|
| Customer | `GET /v1/orders/recent` | Shows last-30-days orders so they can pick one |
| Customer | `POST /v1/complaints` | Submits the complaint; runs the whole pipeline, returns the outcome |
| Customer | `GET /v1/complaints/{id}` | Reloads a past conversation or checks on an escalated one |
| CS/Ops Agent | `GET /v1/ops/queue` | The worklist of stuff needing a human |
| CS/Ops Agent | `GET /v1/ops/complaints/{id}` | Full detail on any complaint, any status — order history, claims, audit trail |
| CS/Ops Agent | `POST /v1/ops/resolutions/{id}/approve` or `/reject` | The actual decision |
| Trust & Safety | `GET /v1/dashboard/metrics` | The 3 PRD success metrics |
| Trust & Safety | `GET /v1/dashboard/audit-log` | Browse everything the system/agents have done |
| Trust & Safety | `POST /v1/dashboard/resolutions/{id}/flag` | Mark a past auto-approval as a false positive |
| Trust & Safety | `GET`/`PATCH /v1/dashboard/policy-config` | Tune the auto-approval caps, no deploy needed |
| System (internal) | `POST /credit` on the mock Loyalty service | FulfillIQ crediting loyalty points |
| System (external) | Stripe refund API | FulfillIQ issuing a real refund (test mode) |
| System (seeded, not live) | order/event data | No real channel systems yet, so this is just loaded by a script |
| Operational (no auth) | `GET /health` | Confirms the app and its dependencies are actually up, before a demo |
| System (internal, POS stand-in) | `POST /v1/store-credit/redeem` | Marks a store-credit code redeemed; prevents double-redemption |

## Design decision: synchronous, not async

`POST /v1/complaints` runs the full pipeline (Claim Interpreter → Policy Engine →
Remediation Executor) **synchronously**, in one HTTP request/response — the same reasoning
used for the mocked Loyalty Platform call in `system-integrations.md`. Nothing in this
pipeline involves a real external wait beyond a Claude API call and our own mocked Loyalty
service, and the product experience is a chat conversation (type a message, get a reply in
a few seconds), not a background job. `GET /v1/complaints/{id}` exists to reload a past
conversation or check whether a since-escalated complaint has been resolved by a human —
not to poll a job queue.

## How the customer picks an order (not a typed order number)

The chat flow is: customer says something went wrong → chat calls
`GET /v1/orders/recent` and shows a short pick-list of that customer's orders from the last
**30 days** → customer selects one → chat asks what happened (or the customer already said
it in the same message) → `POST /v1/complaints` fires with `order_id` set to whichever
order the customer selected, never freely typed or recalled from memory. This mirrors the
real experience that prompted this project (being asked for an order ID in a chat agent)
without requiring the customer to remember or type an order number.

The 30-day window is a fixed application constant (`ORDERS_RECENT_WINDOW_DAYS = 30`), not a
`PolicyConfig` row — unlike the refund auto-approval caps, it doesn't move money or change
autonomy behavior, so it doesn't need to be tunable without a deploy. There is no fallback
in V1 for a complaint about an order outside that window.

Even though the customer can only ever select from orders the backend already knows belong
to them, the backend still independently verifies that any `order_id` it receives on
`POST /v1/complaints` belongs to the authenticated session's `customer_id` before acting on
it. Client-side state (what the UI happened to show) is never trusted server-side — this is
the ownership-verification guardrail from the Phase 1 lessons log (B13): asking for an
identifier is fine UX, but it is never treated as proof of identity or ownership on its own.

## 1. `GET /v1/orders/recent`

Returns the authenticated customer's orders from the last 30 days — enough detail for the
customer (or chat UI) to recognize which order they mean, not the full event history.

```
GET /v1/orders/recent

200 OK
{
  "orders": [
    {
      "id": "ord_a1b2c3d4e5f6",
      "order_number": "KR-4821093",
      "channel": "BOPIS",
      "status": "DELIVERED",
      "total_amount": 54.23,
      "promised_at": "2026-11-28T18:00:00Z",
      "created_at": "2026-11-28T15:12:00Z"
    }
  ]
}
```

## 2. `POST /v1/complaints`

```
POST /v1/complaints
{
  "order_id": "ord_a1b2c3d4e5f6",
  "raw_text": "the lettuce was brown and slimy, and you also sent 2% instead of whole milk"
}
```

**Ownership check first.** If `order_id` doesn't belong to the authenticated customer, the
request fails closed with the same error whether the order doesn't exist at all or belongs
to someone else — never confirm or deny that an order ID exists for another customer:

```
403 Forbidden
{ "error": "order_not_found_for_customer" }
```

On success, the full pipeline runs and the response reflects the final state.
Auto-resolved example:

```
200 OK
{
  "complaint_id": "cmp_9f3e1a2b4c5d",
  "status": "AUTO_RESOLVED",
  "claims": [
    {
      "claim_id": "clm_1122334455",
      "issue_type": "DAMAGED",
      "corroborated": true,
      "resolution": {
        "remediation_type": "REFUND",
        "amount": 4.99,
        "status": "AUTO_APPROVED"
      }
    },
    {
      "claim_id": "clm_6677889900",
      "issue_type": "WRONG_ITEM",
      "corroborated": true,
      "resolution": {
        "remediation_type": "STORE_CREDIT",
        "amount": 3.49,
        "status": "AUTO_APPROVED",
        "store_credit": {
          "code": "SC-7X29-K4MD",
          "qr_data": "data:image/png;base64,...",
          "expires_at": "2027-01-15T00:00:00Z"
        }
      }
    }
  ],
  "message": "I'm sorry about that! I've refunded $4.99 for the lettuce and added $3.49 in store credit for the milk substitution — you'll see both shortly."
}
```

Escalated example — same shape, different `status` and resolution state, no dollar amount
promised to the customer yet:

```
200 OK
{
  "complaint_id": "cmp_9f3e1a2b4c5d",
  "status": "ESCALATED",
  "claims": [
    {
      "claim_id": "clm_1122334455",
      "issue_type": "DAMAGED",
      "corroborated": true,
      "resolution": {
        "remediation_type": "REFUND",
        "amount": 4.99,
        "status": "PENDING_HUMAN_APPROVAL"
      }
    }
  ],
  "message": "Thanks for flagging this — I've passed it to our team and someone will follow up shortly."
}
```

Other error cases: `404` if `order_id` is well-formed but doesn't exist at all (kept
distinct from the `403` ownership case above, since the two mean different things even
though both are rejections); `422` if `raw_text` is empty or unreasonably long; `429 Too
Many Requests` if the customer has exceeded `complaint_rate_limit_per_day` (a tunable
`PolicyConfig` value, default 10) — see `threat-model.md`, Threat 6.

## 3. `GET /v1/complaints/{id}`

Same ownership check as above (the complaint's `customer_id` must match the session), same
response shape as the `POST` call — lets the chat UI reload a past conversation or check
whether an escalated complaint has since been resolved by a human.

```
GET /v1/complaints/cmp_9f3e1a2b4c5d

200 OK
{ ...same shape as the POST /v1/complaints response, reflecting current state... }

403 Forbidden  (not this customer's complaint)
{ "error": "complaint_not_found_for_customer" }
```

---

# Chunk 2 — CS/Ops-facing endpoints

These require a `USER` session (role `CS_AGENT` or `ADMIN`) — a different auth context from
chunk 1's customer session. This is the human side of the escalation path named in the
customer-workflow diagram.

## 4. `GET /v1/ops/queue`

The escalation worklist. For V1 this is everything currently sitting in `ESCALATED` /
`PENDING_HUMAN_APPROVAL`, returned oldest-first (FIFO) — no filtering, sorting, or
assignment options yet; any agent can pick up any item.

```
GET /v1/ops/queue

200 OK
{
  "queue": [
    {
      "complaint_id": "cmp_9f3e1a2b4c5d",
      "order_number": "KR-4821093",
      "submitted_at": "2026-12-01T14:03:00Z",
      "waiting_minutes": 42,
      "claims": [
        {
          "claim_id": "clm_1122334455",
          "issue_type": "DAMAGED",
          "corroborated": true,
          "resolution": {
            "remediation_type": "REFUND",
            "amount": 4.99,
            "status": "PENDING_HUMAN_APPROVAL"
          }
        }
      ]
    }
  ]
}
```

## 5. `GET /v1/ops/complaints/{id}`

Full detail on **any** complaint, regardless of status — not restricted to escalated ones.
It's a general lookup (a customer calling back about something already auto-resolved,
Trust & Safety pulling one specific complaint instead of scanning the audit-log stream),
not solely the escalation-review view. For a complaint that's `ESCALATED`, this is also
what the agent uses to decide; for one that's `AUTO_RESOLVED`, `audit_trail` just reflects
`AUTO_APPROVED` instead. This reuses `AuditLogEntry` rather than inventing a new
"why was this escalated" field — the Policy Engine already writes its reasoning as free
text to the audit log at the moment it decides something, whichever way, so surfacing that
here keeps the schema consistent instead of duplicating the same information in a new
column.

```
GET /v1/ops/complaints/cmp_9f3e1a2b4c5d

200 OK
{
  "complaint_id": "cmp_9f3e1a2b4c5d",
  "raw_text": "the lettuce was brown and slimy...",
  "status": "ESCALATED",
  "submitted_at": "2026-12-01T14:03:00Z",
  "order": {
    "id": "ord_a1b2c3d4e5f6",
    "order_number": "KR-4821093",
    "channel": "BOPIS",
    "promised_at": "2026-11-28T18:00:00Z",
    "total_amount": 54.23,
    "events": [
      { "event_type": "SUBSTITUTED", "item_sku": "SKU-4471", "occurred_at": "2026-11-28T17:40:00Z" }
    ]
  },
  "claims": [
    {
      "claim_id": "clm_1122334455",
      "issue_type": "DAMAGED",
      "matched_event_id": "evt_...",
      "match_confidence": 0.91,
      "corroborated": true,
      "resolution": {
        "resolution_id": "res_...",
        "remediation_type": "REFUND",
        "amount": 4.99,
        "status": "PENDING_HUMAN_APPROVAL"
      }
    }
  ],
  "audit_trail": [
    {
      "action": "ESCALATED",
      "actor_type": "POLICY_ENGINE",
      "reasoning": "Customer has 6 remediations in trailing 90 days — at count cap. Routed to human.",
      "occurred_at": "2026-12-01T14:03:02Z"
    }
  ]
}
```

## 6. `POST /v1/ops/resolutions/{id}/approve` and `POST /v1/ops/resolutions/{id}/reject`

The core actions. For V1, approve executes the resolution exactly as proposed — no amount
override; that's named as V2 work, consistent with the other simplifications already named
in the data model. Reject requires a reason; approve takes an optional note instead, since
the approval itself is the record.

```
POST /v1/ops/resolutions/res_.../approve
{ "note": "confirmed via photo attached to complaint" }   // optional

200 OK
{
  "resolution_id": "res_...",
  "status": "COMPLETED",
  "complaint_status": "HUMAN_RESOLVED"
}
```

```
POST /v1/ops/resolutions/res_.../reject
{ "reason": "order events show no substitution occurred on this SKU" }   // required

200 OK
{
  "resolution_id": "res_...",
  "status": "REJECTED",
  "complaint_status": "HUMAN_RESOLVED"
}
```

Both write an `AuditLogEntry` (`actor_type: HUMAN_USER`, `actor_id` = the agent's
`USER.id`, `reasoning` = the note/reason) and move `Complaint.status` to `HUMAN_RESOLVED`
with `resolved_by: HUMAN` and `resolved_at` set, stopping the time-to-resolution clock.
Approve additionally triggers the same Remediation Executor the auto-path uses (a real
Stripe/Loyalty call), so `status` can come back `FAILED` instead of `COMPLETED` if that call
fails.

Error cases: `409 Conflict` if the resolution isn't currently `PENDING_HUMAN_APPROVAL`
(someone else already acted on it — a real possibility in a shared queue with no
assignment model yet); `403` if the session's user role isn't `CS_AGENT`/`ADMIN`.

---

# Chunk 3 — Trust & Safety/dashboard endpoints and system-to-system calls

## 7. `GET /v1/dashboard/metrics`

The three PRD success metrics, computed on read from existing tables rather than a
separate metrics table. **Admin role only for now** (`ADMIN`); a `CS_AGENT` gets 403. Trust & Safety is the intended audience, but that role has no login path yet.
Rates are `null` when there is nothing to divide by. Time-to-resolution is split by outcome, since the PRD asks for the agent's own time separately for auto-resolved and escalated cases.
Where each number comes from: deflection rate from `Complaint.status`, time-to-resolution from
`submitted_at`/`resolved_at`, false-approval rate from `Resolution.flagged_false_positive`.

```
GET /v1/dashboard/metrics?window_days=30

200 OK
{
  "window_days": 30,
  "deflection_rate": 0.78,
  "complaints_decided": 4,
  "time_to_resolution": {
    "auto_resolved": { "count": 2, "median_seconds": 90, "p90_seconds": 114 },
    "human_resolved": { "count": 1, "median_seconds": 1200, "p90_seconds": 1200 }
  },
  "false_approval_rate": 0.015,
  "false_approval": { "auto_approvals_completed": 2, "flagged": 0 }
}
```

## 8. `GET /v1/dashboard/audit-log`

Read-only, filterable by entity type and date range.

```
GET /v1/dashboard/audit-log?entity_type=Resolution&from=2026-11-01&to=2026-12-02

200 OK
{
  "entries": [
    {
      "id": "aud_...",
      "entity_type": "Resolution",
      "entity_id": "res_...",
      "actor_type": "POLICY_ENGINE",
      "action": "AUTO_APPROVED",
      "reasoning": "...",
      "occurred_at": "..."
    }
  ]
}
```

## 9. `POST /v1/dashboard/resolutions/{id}/flag`

Admin role only. Only a completed auto-approval (no human approver) can be flagged. Flagging twice returns 409, a human-approved resolution returns 409, an unknown id returns 404. Writes a `FLAGGED_FALSE_POSITIVE` audit entry.

Trust & Safety marking an already-completed auto-approval as a false positive after the
fact — distinct from CS/Ops rejecting a `PENDING_HUMAN_APPROVAL` resolution (chunk 2),
which happens before completion. This one is retrospective.

```
POST /v1/dashboard/resolutions/res_.../flag
{ "reason": "corroborated event was actually a data entry error upstream" }

200 OK
{ "resolution_id": "res_...", "flagged_false_positive": true }
```

## 10. `GET /v1/dashboard/policy-config` and `PATCH /v1/dashboard/policy-config/{key}`

Tuning the auto-approval caps without a code deploy, per the PRD.

```
PATCH /v1/dashboard/policy-config/refund_auto_max_amount_90d
{ "value": "250" }

200 OK
{ "key": "refund_auto_max_amount_90d", "value": "250", "updated_by": "usr_...", "updated_at": "..." }
```

This writes an `AuditLogEntry` with `before_state`/`after_state` capturing the old and new
value — the one case in the whole system where those two fields actually get used, since
every other audit entry is a one-way action record rather than a state change.

## 11. System-to-system — the mock Loyalty service

The contract for the small separate service from the Option A decision
(`system-integrations.md`), called by the Remediation Executor.

```
POST /credit   (internal, mock-loyalty-service)
{ "loyalty_membership_id": "LM-882013", "points": 500, "idempotency_key": "idem_abc123" }

200 OK
{ "external_confirmation_id": "loy-conf-9f2e", "status": "CONFIRMED" }
```

No real ledger or delay — it confirms immediately, which is honestly what "mock" means
here. Replaying the same `idempotency_key` returns the original confirmation rather than
crediting twice.

## 12. Stripe

Not FulfillIQ's contract to design — a real external API (test mode). Documented here only
as what we send via Stripe's own refund endpoint: `stripe_payment_intent_id` (from the
original order), `amount`, and our own `idempotency_key`.

## 13. `GET /health`

Added per `NFR.md`'s availability requirement — a fast, no-auth operational check that the
app and its dependencies are actually reachable, used before demos/walkthroughs rather than
finding out live that something's down.

```
GET /health

200 OK
{ "status": "ok", "database": "ok", "loyalty_service": "ok" }

503 Service Unavailable
{ "status": "degraded", "database": "ok", "loyalty_service": "unreachable" }
```

## 14. Order/event ingestion from fulfillment channels

`system-integrations.md` shows channel systems feeding FulfillIQ, but there's no real
channel system to integrate with at this project's scale. For V1, order and event data is
seeded directly into the database by a script rather than received through a live
webhook-receiving endpoint — a named simplification, not something built and faked.

## 15. `POST /v1/store-credit/redeem`

A gap found after the fact (by a direct question, not by review): the data model and
chunk 1's `store_credit` payload both imply a redemption lifecycle (`StoreCreditRedemption.
redeemed_at`, starting `null`), but no endpoint ever existed to actually redeem a code. Real
redemption happens by scanning a QR code at a physical store POS, which this project has no
way to integrate with — this endpoint is a minimal stand-in for what that POS integration
would call, built for demo completeness rather than left unaddressed.

Internal/system auth (a POS-system credential, not a customer or CS/Ops session).

```
POST /v1/store-credit/redeem
{ "code": "SC-7X29-K4MD" }

200 OK
{
  "code": "SC-7X29-K4MD",
  "status": "REDEEMED",
  "amount": 3.49,
  "redeemed_at": "2026-12-08T14:02:00Z"
}
```

Error cases: `404` if the code doesn't exist at all; `409 Conflict` if the code was
**already redeemed** — the one real guardrail here, since a store-credit code is
effectively a bearer credential (whoever has it can use it), so without this check the same
code could be redeemed twice; `410 Gone` if `expires_at` has passed.

Writes an `AuditLogEntry` (`actor_type: SYSTEM`, `entity_type: StoreCreditRedemption`,
`action: REDEEMED`), consistent with every other state-changing action in this system.

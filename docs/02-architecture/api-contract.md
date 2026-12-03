# FulfillIQ — API Contract

**Phase:** 2 — Architecture
**Scope:** Chunk 1 of 3 — customer-facing endpoints. CS/Ops-facing and Trust & Safety /
system-to-system endpoints follow in later chunks.

All endpoints are versioned under `/v1`. Authentication for customer-facing endpoints is
**session-based** — the backend already knows the authenticated `customer_id` from the
session; the customer never supplies their own customer ID directly.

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
        "status": "AUTO_APPROVED"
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
though both are rejections); `422` if `raw_text` is empty or unreasonably long.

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

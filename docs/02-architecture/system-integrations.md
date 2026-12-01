# FulfillIQ — External System Integrations

**Phase:** 2 — Architecture
**Diagram type:** System-integration view (what FulfillIQ talks to outside itself — see
`customer-workflow.md` for the human-facing request path instead)

```mermaid
flowchart TB
    fulfillment[["Fulfillment Channel Systems<br/>BOPIS / Ship-from-DC<br/>Ship-from-Store / 3P Delivery"]]
    fulfilliq["FulfillIQ<br/>Resolution Agent"]
    claudeapi[["Claude / Anthropic API"]]
    stripe[["Stripe<br/>test mode"]]
    loyalty[["Loyalty / Rewards Platform<br/>simulated"]]

    fulfillment ==>|"order & fulfillment events<br/>(continuous feed)"| fulfilliq

    fulfilliq -->|"1. complaint + order context"| claudeapi
    claudeapi -->|"2. classification + corroboration reasoning"| fulfilliq

    fulfilliq -->|"3a. refund request"| stripe
    stripe -->|"4a. refund confirmation (webhook)"| fulfilliq

    fulfilliq -->|"3b. points credit request"| loyalty
    loyalty -->|"4b. credit confirmation"| fulfilliq

    classDef core fill:#e6f4ea,stroke:#2e7d4f,stroke-width:3px,color:#0d3321,font-weight:bold,font-size:18px;
    classDef system fill:#fef6e0,stroke:#c98a1b,stroke-width:2px,color:#4c3a0e,font-size:17px;

    class fulfilliq core;
    class fulfillment,claudeapi,stripe,loyalty system;

    linkStyle 0 stroke:#2e7d4f,stroke-width:4px;
```

A rendered SVG of this diagram is included alongside this file (`system-integrations.svg`)
for viewing outside GitHub's Markdown renderer.

## Reading the diagram

- **Fulfillment Channel Systems feed in continuously** (thick green arrow) — this is the
  raw event stream the order-aggregation layer consolidates into the unified order
  timeline described in the PRD. It's one-directional: FulfillIQ never writes back to the
  fulfillment channels themselves.
- **Claude / Anthropic API (steps 1–2)** always gets called first for a given complaint —
  it's the classification + corroboration reasoning step from the customer-workflow
  diagram's decision point.
- **Stripe and Loyalty (3a/4a vs. 3b/4b) are mutually exclusive per case**, not both called
  every time — which one fires depends on which remediation type the policy engine resolves
  to for that specific claim (refund vs. points vs. store credit — store credit has no
  external call at all, since it's purely internal to FulfillIQ, which is why it isn't
  pictured here).
- **Every outbound call waits for a confirmation** (steps 4a/4b) before FulfillIQ considers
  the case resolved — no fire-and-forget remediations.

## Deliberate scope exclusion: Trust & Safety

Trust & Safety is intentionally left off this diagram. Their relationship to FulfillIQ
(tuning policy thresholds, auditing the abuse-signal log) is an oversight loop, not a live
system dependency on the request path — mixing a human-oversight relationship into a
diagram of machine-to-machine integrations would blur two different concerns into one
picture. That relationship is covered in the PRD's persona section instead of as a fourth
diagram, since a dedicated diagram for a single review relationship would add more visual
overhead than it clarifies at this project's scope.

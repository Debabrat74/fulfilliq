# Customer ↔ FulfillIQ Core Workflow

**Phase:** 2 — Architecture
**Diagram type:** Core user journey (not a system-context diagram — see `system-context.md`
for the external-system view)

This is the live request path a customer actually experiences, isolated from everything
else the system talks to, so the decision logic is the thing your eye lands on, not the
wiring.

```mermaid
flowchart LR
    customer(["Customer"])
    agent["FulfillIQ<br/>Resolution Agent"]
    decision{"Eligible &<br/>corroborated by<br/>order data?"}
    autoresolve["Auto-resolve:<br/>loyalty points /<br/>store credit / refund"]
    escalate["Escalate with<br/>gathered context"]
    csagent(["CS / Ops Agent"])

    customer ==>|"1. submits complaint via chat"| agent
    agent -->|"2. pulls order timeline,<br/>runs policy checks"| decision
    decision -->|"Yes"| autoresolve
    decision -->|"No / uncertain"| escalate
    autoresolve ==>|"3a. resolution delivered"| customer
    escalate --> csagent
    csagent ==>|"3b. reviews & resolves"| customer

    classDef person fill:#e8f0fe,stroke:#4472ca,stroke-width:2px,color:#1a2b4c,font-size:18px;
    classDef core fill:#e6f4ea,stroke:#2e7d4f,stroke-width:3px,color:#0d3321,font-weight:bold,font-size:18px;
    classDef decision fill:#fff4e5,stroke:#c98a1b,stroke-width:2px,color:#4c3a0e,font-size:17px;
    classDef outcome fill:#f3e8fd,stroke:#7c4dbf,stroke-width:2px,color:#3a235c,font-size:17px;

    class customer,csagent person;
    class agent core;
    class decision decision;
    class autoresolve,escalate outcome;

    linkStyle 0 stroke:#2e7d4f,stroke-width:4px;
    linkStyle 4 stroke:#2e7d4f,stroke-width:4px;
    linkStyle 6 stroke:#2e7d4f,stroke-width:4px;
```

A rendered SVG of this diagram is included alongside this file (`customer-workflow.svg`)
for viewing outside GitHub's Markdown renderer.

## Reading the diagram

- **Thick green path** — the two possible ways a customer actually gets an answer:
  instantly from the agent, or eventually from a human. Everything else is internal
  plumbing in service of one of those two outcomes.
- **The single decision diamond** is the entire V1 policy engine from the PRD, collapsed to
  one question: is this claim both within policy (frequency/dollar caps) *and* corroborated
  by a real event in the order's data? One "yes," one "no," nothing in between — V1 is
  deliberately binary, not a confidence score with multiple thresholds (that nuance is
  deferred to V2, same as the ML fraud scoring).
- **Step numbering (1, 2, 3a/3b)** mirrors the Time-to-Resolution metric from the PRD:
  step 1 is the "start the clock" timestamp, 3a/3b is "stop the clock" — whichever path
  gets taken.

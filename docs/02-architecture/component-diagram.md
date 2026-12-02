# FulfillIQ — Component Diagram

**Phase:** 2 — Architecture
**Diagram type:** Internal component view (what's inside the FulfillIQ box — see
`customer-workflow.md` for the human-facing journey and `system-integrations.md` for
external-system calls; this diagram deliberately omits both, to stay focused on internal
structure only).

```mermaid
flowchart LR
    api["API Layer<br/>chat intake + dashboard serving"]
    aggregation["Order Aggregation<br/>Service"]
    interpreter["Claim Interpreter<br/>Claude-backed NLU"]
    policy["Policy Engine<br/>deterministic rules"]
    executor["Remediation Executor"]
    db[("Database")]
    dashboard["Ops / Trust & Safety<br/>Dashboard"]

    api ==>|"1. complaint text"| interpreter
    interpreter ==>|"3. structured claim(s)<br/>+ match confidence"| policy
    policy ==>|"5. approved remediation<br/>+ amount"| executor
    executor ==>|"6. result"| api
    policy -.->|"5b. escalate + context<br/>if not approved"| api

    aggregation -->|"writes order<br/>& event data"| db
    db -->|"2. order timeline"| interpreter
    db -->|"4. claim history<br/>(frequency / $ caps)"| policy
    executor -->|"writes resolution<br/>+ audit entry"| db
    db -->|"reads metrics<br/>+ audit log"| dashboard

    classDef io fill:#e8f0fe,stroke:#4472ca,stroke-width:2px,color:#1a2b4c,font-size:16px;
    classDef ai fill:#f3e8fd,stroke:#7c4dbf,stroke-width:3px,color:#3a235c,font-size:17px,font-weight:bold;
    classDef det fill:#fef6e0,stroke:#c98a1b,stroke-width:2px,color:#4c3a0e,font-size:16px;
    classDef data fill:#eceff1,stroke:#546e7a,stroke-width:2px,color:#263238,font-size:16px;

    class api,dashboard io;
    class interpreter ai;
    class aggregation,policy,executor det;
    class db data;

    linkStyle 0 stroke:#7c4dbf,stroke-width:4px;
    linkStyle 1 stroke:#7c4dbf,stroke-width:4px;
```

A rendered SVG of this diagram is included alongside this file (`component-diagram.svg`) for
viewing outside GitHub's Markdown renderer.

## The seven components

| Component | Role | AI or deterministic? |
|---|---|---|
| **API Layer** | Chat intake from the customer; serves the ops dashboard | Plain code |
| **Order Aggregation Service** | Consolidates cross-channel fulfillment events (BOPIS, ship-from-DC, ship-from-store, 3P delivery) into one unified order timeline | Plain code |
| **Claim Interpreter** | Parses free-text complaints into structured claims, semantically matches each against the order timeline, drafts the customer-facing reply | **Claude-backed (the only AI component in the system)** |
| **Policy Engine** | Applies the V1 rules from the PRD — 90-day frequency cap, dollar cap, and the final corroboration yes/no — using the Claim Interpreter's structured output as input | Plain, deterministic code |
| **Remediation Executor** | Carries out an approved remediation (calls Stripe/Loyalty — detailed in `system-integrations.md`), writes the resolution and audit entry | Plain code |
| **Database** | Orders, events, claims, resolutions, audit log | — |
| **Ops / Trust & Safety Dashboard** | Read-only view into deflection rate, time-to-resolution, false-approval rate, and the audit log | Plain code |

## Why only one component is AI-backed

This diagram is a direct answer to a question worth asking about any AI product: *where
exactly does the AI add value, versus where would a plain API have worked just as well?*
The honest answer here is narrow and deliberate — the Claim Interpreter is the **only**
component backed by an LLM, because translating an unstructured chat message ("the lettuce
was brown and slimy, and you also sent 2% instead of whole milk") into structured claims is
the one job a plain REST API genuinely cannot do; everything downstream of that translation
— the approval decision, the money-moving action — is ordinary, auditable, deterministic
code. This mirrors the "don't trust the claim, trust the data" principle from the PRD: the
LLM proposes a structured interpretation of what the customer said; the Policy Engine, in
plain code, decides what happens next.

## Design decision carried over from the customer-workflow diagram

The Policy Engine and Remediation Executor are **separate components**, not one "agent"
that both decides and acts. This keeps the component that moves money or issues credit
(the Executor) strictly downstream of, and dependent on, a decision made in deterministic
code (the Policy Engine) — never directly reachable from the LLM-backed Claim Interpreter.

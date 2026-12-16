# FulfillIQ — Lessons Log (Tech/AI PM Interview Prep)

A running record of concepts worth being fluent in for FAANG-style Technical/AI PM
interviews, each tied to a real decision made on this project rather than studied in the
abstract. Organized in two tracks: **Engineering Literacy** (so you can credibly talk with
engineers and not be talked over) and **Product Judgment** (the trade-off calls a PM is
actually evaluated on). New entries get appended as we go — don't reorder past entries,
since the dated sequence is itself evidence of a real working process.

---

## Track A — Engineering Literacy

### A1. Git vs. GitHub
**Concept:** Git is the local version-control tool (tracks changes, works offline, no
account needed). GitHub is one of several companies that *hosts* Git repositories in the
cloud and adds collaboration features (PRs, issues, Actions) on top. Git existed years
before GitHub; GitLab/Bitbucket are competitors doing the same hosting job.
**Why it matters in an interview:** PMs get asked to reason about engineering workflows
(code review process, release cadence, CI/CD) — conflating "the tool" with "the hosting
platform" is a quick tell of surface-level fluency.
**Where it showed up here:** Set up a real local repo, then separately reasoned about
when/how to push it to GitHub for the public portfolio link.

### A2. Kernel, basics
**Concept:** The kernel is the core of an OS — the layer that talks to hardware (CPU,
memory, disk) and arbitrates who gets to use it. Every other program depends on it but
never touches it directly.
**Why it matters:** Explains *why* Docker can't "just run" on Windows — Docker's isolation
tricks are built on Linux kernel features specifically.

### A3. WSL2 and Docker Desktop
**Concept:** WSL2 ("Windows Subsystem for Linux v2") runs a real, lightweight Linux kernel
inside Windows. Docker Desktop on Windows uses WSL2 as its engine room (a dedicated
`docker-desktop` WSL distro) instead of a heavyweight full VM (the old Hyper-V approach),
because Docker fundamentally needs a Linux kernel to do its isolation work.
**Where it showed up here:** Diagnosed a `wsl --install` error by realizing WSL was already
present (`wsl --list --verbose` showed an existing `Ubuntu` distro plus a `docker-desktop`
distro, proof Docker Desktop had already been installed once).

### A4. Python installation = a runtime environment
**Concept:** Source code is inert text until something executes it. Installing Python
installs the *interpreter* — the runtime that actually reads and runs `.py` files — plus
`pip` (package manager) and a standard library.
**Why it matters:** PMs are expected to understand build vs. run distinctions well enough
to reason about deploy pipelines, not just say "ship the code."

### A5. pip
**Concept:** Python's package manager — installs pre-built libraries (FastAPI, the
Anthropic SDK, etc.) so you don't write everything from scratch. `requirements.txt` is the
shopping list; `pip install -r requirements.txt` installs it all in one command. Same role
as `npm` (JavaScript) or `apt` (Ubuntu system packages).

### A6. VPS (Virtual Private Server)
**Concept:** A hosting company partitions one physical machine into multiple isolated,
independently-rooted servers. Sits between shared hosting (cheap, heavily restricted, no
root/Docker) and a dedicated server (a whole physical machine, costly, unnecessary here).
**Where it showed up here:** Evaluated a real Hostinger KVM1 VPS (1 vCPU / 4GB RAM / Ubuntu
24.04, already running n8n) as the Phase 4 deployment target — including the realistic
constraint that an existing workload (n8n) was already sharing that box's limited resources.

### A7. SSH
**Concept:** Secure Shell — remotely logging into and controlling another machine over an
encrypted connection, as if sitting in front of it. The mechanism that makes "deploying to
a server" possible at all.
**Security practice flagged in the moment:** never paste a server's root password or SSH
private key into a chat session — when the time comes, run the connection command yourself
in your own terminal.

### A8. Docker locally vs. on the VPS — dev/prod parity
**Concept:** Even with a real deployment target already available, you still want Docker
*locally* — it's your safe sandbox to build and test the exact same container setup before
shipping the same image to production. Skipping local Docker and editing live on a shared
VPS (one that's also running another real workload) is a bad habit, not a shortcut.
**Product framing:** this is literally "build once, run anywhere" — the core promise of
containerization — practiced, not just defined.

### A9. File-mode noise on a Windows-mounted git repo
**Concept:** Extracting files onto a Windows-hosted filesystem (even under WSL) can flip
Unix permission bits (644 → 755) without changing any actual content. `git status` will
report every file as "modified" with a `git diff --stat` showing 0 insertions/deletions —
the tell that it's a mode-only artifact, not a real change. Fix: `git config core.fileMode
false` for that repo, so git stops tracking permission bits it can't reliably preserve
across the Windows/Linux boundary.
**Why it matters:** a small, concrete example of a cross-platform engineering gotcha that's
easy to misdiagnose as "something broke" when nothing actually did.

---

## Track B — Product Judgment

### B1. A problem statement needs a "who feels the pain," not just a "what's broken"
**Concept:** "Customers get frustrated with bad substitutions" is an observation. A usable
problem statement names the mechanism (finite support bandwidth → wait times → inconsistent
resolution) and the cost (trust erosion + support cost), because that's what justifies
*why this is worth building* rather than just *what it does*.

### B2. "Visibility" is not a requirement until you say visibility into *what*
**Concept:** The first draft of the Trust & Safety persona's need was "a dashboard to see
what the agent is doing." That's not actually buildable — it hides an unstated dependency:
*an algorithm that decides what's worth surfacing.* Spotting this before engineering
discovers it the hard way is a concrete, demonstrable example of product judgment, not just
a nice idea.
**Resulting design:** a per-claim corroboration check (does the claim match a real event
already in the order's data?) plus cross-claim pattern signals (frequency, cumulative
dollar value, repeated item-category claims, account clustering) — named as the actual
algorithm Trust & Safety's visibility depends on.

### B3. Don't trust the claim — trust the data
**Concept:** The agent doesn't resolve a complaint because the customer said so; it
requires the claim to be corroborated by an independent signal already present in the
order's cross-channel event timeline. This single design rule is what keeps "fast
resolution" from becoming "easy to game" — the same tension a real system (e.g., the
Chipotle AI agent that issued a free-meal credit) has to solve, whether or not it's visible
to the end user.

### B4. Explicit autonomy tiers, set by financial reversibility
**Concept:** Not all remediations carry the same risk, so they shouldn't carry the same
autonomy:
- **Loyalty points** — internal ledger, fully reversible → fully autonomous within caps.
- **Store credit** — internal, reversible → fully autonomous within caps.
- **Refund** — real money through a real (test-mode) payment gateway, not easily reversible
  → agent recommends, human-gated above a cap.
**Why it matters:** "how much autonomy should the AI have" is close to the single most
common question in an AI PM interview. Answering it with a reasoned, risk-tiered design
beats a vague "we'll have a human review it sometimes."

### B5. Scope a V1 that is explainable, name the V2 you're deferring
**Concept:** V1 uses deterministic, auditable rules (a 90-day claim-frequency cap grounded
in Kroger's real existing policy window, a dollar cap, the corroboration check) instead of
a machine-learning fraud model. The ML-based anomaly scoring is explicitly named as V2 /
future work in the PRD — not quietly dropped, not pretended-away. Stating the limits of
your own V1 is a credibility signal, not a weakness.

### B6. Ground design parameters in real business rules when you have them
**Concept:** The 90-day lookback for claim frequency isn't an invented number — it's
Kroger's actual existing policy window. Reusing a real constraint you know, and saying so
explicitly, reads as authentic domain expertise rather than a generic made-up demo.

### B7. Metrics need an honest measurement plan, not just a name
**Concept:** "Time-to-resolution vs. today's baseline" sounds like one metric; it's
actually two numbers (today's wait+handle time vs. the agent's resolution time) and a
comparison — and this project has no access to Kroger's real baseline numbers. The PRD
states the baseline comparison as a clearly labeled **assumption**, and separates out what
*is* honestly measurable from the demo itself (the agent's own resolution time, split by
auto-resolved vs. escalated). Claiming a precise improvement percentage you can't actually
back up is the kind of thing that gets dismantled in a rigorous interview loop.

### B8. Decide what NOT to measure, and say why
**Concept:** Customer satisfaction (CSAT) was deliberately left out of the headline demo
metrics — not because it's unimportant, but because it isn't honestly measurable without
real users. Naming it as "a real-production metric, not a demo metric" is more credible
than quietly measuring something you can't actually produce.

### B9. A portfolio decision can itself be a privacy/security judgment call
**Concept:** Before the first git commit, paused to flag that a public GitHub repo
permanently exposes whatever email is attached to its commits — and offered GitHub's
private "noreply" email alternative as an option. Small, but it's the same instinct a real
PM needs for anything touching user data: notice the exposure before it's shipped, not
after.

---

*(Log continues as the project moves through Phase 2 — Architecture.)*

### A10. CI vs. CD — two different tools, two different questions (corrected)
**Concept:** A typical engineering workflow: a **feature branch** isolates one unit of work;
a **Pull Request** proposes merging it back and triggers human review plus automated
checks; **GitHub Actions runs CI** on every PR — builds and tests the change, blocking the
merge if anything's red — answering *"is this change safe to merge?"*. Once merged, code
lands on a **release branch** (a stabilization snapshot, bug-fixes-only, cut periodically
from main so feature work continues in parallel elsewhere). **Harness** — a dedicated CD
platform (not a generic "test harness," an actual product, harness.io) — then takes over
deployment: it answers *"how does a merged change actually get live?"*, reading **Helm
charts** to know how to roll the app out.
**Correction from the first draft of this entry:** originally guessed "harness" meant a
generic CI test-runner. Corrected per direct info: GitHub Actions = CI, Harness = CD,
driven by Helm charts. Leaving the wrong version struck through below rather than deleting
it — in a real engineering log, catching and correcting your own misunderstanding on the
record is more credible than a quietly-perfect first draft.
**Why it matters:** "walk me through your team's CI/CD pipeline" is a near-universal
technical-PM interview question. Naming the *actual tools* at each stage (not just the
concepts) and knowing what Helm charts are *for* signals you've actually worked next to
this stack, not just read about it.
**Where this applies here:** Phase 4 will build a deliberately smaller version of this
shape — feature branch → PR → GitHub Actions (CI) → merge → a simple GitHub Actions deploy
step to the Hostinger VPS — *not* Kubernetes/Helm/Harness, since a single-VPS docker-compose
deployment doesn't need a Kubernetes-oriented CD platform. That's a deliberate scope
decision, not a gap: see B10 below for why.


### B10. Match your deployment tooling to your actual scale — don't cargo-cult the enterprise stack
**Concept:** Kroger's real stack (GitHub Actions for CI, Harness for CD, Helm charts
targeting a Kubernetes cluster) exists because Kroger runs many services at a scale where
Kubernetes' orchestration (self-healing, auto-scaling, canary/blue-green rollouts across a
fleet of nodes) earns its complexity. This project deploys to a single 1-vCPU/4GB VPS —
Kubernetes there would be pure overhead with nothing to orchestrate. The deliberate choice
here is GitHub Actions doing both CI *and* a simple CD step (SSH + docker-compose up),
skipping Helm/Kubernetes/Harness entirely.
**Why it matters:** a common interview trap is assuming "bigger/more well-known tool" always
signals better engineering judgment. The stronger answer is explaining *why* a given scale
justifies (or doesn't justify) a given tool — matching the solution to the constraint,
not to what's trendiest.

### A11. Diagrams as code
**Concept:** Instead of drawing a diagram by hand in a tool like Visio or draw.io and saving
a binary image, Mermaid describes a diagram as plain text (nodes, arrows, labels) in a
`.mmd` file. That text is the actual source of truth — editable, diffable in git like any
other code change, and reviewable in a PR the same way a code change would be. The diagram
*image* is then a generated artifact, not something hand-maintained:
- **`.mmd`** — the source. Edited directly, or interactively at mermaid.live for instant
  visual feedback without installing anything.
- **`.svg` / `.png`** — rendered output, regenerated from the source whenever it changes
  (we used the `mmdc` command-line tool for this). Never hand-edited.
- **`.md`** — the actual document a person reads; embeds the Mermaid source inside a code
  block so GitHub renders the diagram natively right there on the page, plus the prose
  explaining how to read it.
**Why it matters:** a binary diagram image (a PNG you dragged out of draw.io) has no
meaningful diff — git just sees "the image changed," with no way to review *what* changed
or why. A text-based diagram source has a real diff, just like code, which is exactly the
property that makes "diagrams reviewed in a PR, same as code" possible at all. Being able to
explain *why* a team keeps architecture diagrams as versioned text instead of static images
pasted into a wiki is a concrete, demonstrable piece of engineering-process maturity.
**Where it showed up here:** both Phase 2 diagrams (`customer-workflow` and
`system-integrations`) follow exactly this split — source, rendered image, and documentation
as three separate files with three separate jobs, rather than one flat picture with no
editable history behind it.

### B11. Scope AI narrowly: translation and judgment-at-the-margins, not the decision itself
**Concept:** Prompted by a direct, good question — "where does AI actually come into this,
seems like just APIs would work" — the honest answer turned out to be: almost nowhere, and
that's by design. A plain API/database approach handles the dollar caps, the frequency caps,
and (if the input were structured) even the corroboration check. The one thing a plain API
cannot do is **turn an unstructured chat message into the structured data those deterministic
rules need** — e.g. "the lettuce was brown and slimy, and you also sent 2% instead of whole
milk" becoming two separate structured claims with item + issue type. That translation step
(NLU — Natural Language Understanding) is where AI earns its place; everything downstream —
the approval decision, the money-moving action — stays plain, auditable code.
**Resulting design:** the component diagram has exactly one AI-backed box (the Claim
Interpreter) out of seven. The Policy Engine (deterministic rules) and Remediation Executor
(calls Stripe/Loyalty) are both plain code, deliberately kept unreachable from the LLM
directly — the Claim Interpreter proposes a structured interpretation, the Policy Engine
disposes of it.
**Why it matters:** "why does this need AI, couldn't you have built it with regular APIs" is
a near-canonical AI PM interview question, and a lot of candidates answer it defensively
("AI makes it smarter/better") instead of precisely. The stronger answer names exactly which
step requires language understanding or fuzzy judgment, and defends keeping everything else
deterministic — which is also a direct, practical answer to "how do you keep an AI agent
auditable and prevent it from silently making financial decisions."

### B12. Use a real business rule as the default, and name the uniform-ness as a simplification
**Concept:** When asked for the actual refund cap, the answer wasn't an invented number —
it was a real rule: no more than 6 refunds or $300 total per customer in a trailing 90-day
window, whichever trips first. Rather than inventing separate, more "sophisticated" caps for
loyalty points and store credit, V1 applies this identical 6/$300 cap to all three
remediation types — a deliberate simplification, explicitly labeled as one in the PRD and
data model, with "give each remediation type its own cap" named as V2 work.
**Why it matters:** there's a recurring temptation in system design interviews to reach for
the more sophisticated-sounding answer (differentiated caps per risk tier) even when a
uniform rule is genuinely fine for the scope at hand. The stronger move is picking the
simpler rule on purpose and saying so explicitly — "these are intentionally the same for
now, here's the real refinement I'd make at the next stage" — rather than either
over-engineering prematurely or quietly leaving the simplification unstated.
**Where it showed up here:** `docs/02-architecture/data-model.md`'s `PolicyConfig` section,
and the PRD's V1 scope table, both now cite this rule by its real numbers instead of a
placeholder threshold.

### B13. Asking for an identifier is fine; acting on one unchecked is not (self-correction)
**Concept:** Real-world correction to the previous entry's instinct: a logged-in customer
being asked for their order number (as a real app's support chat does) is normal, helpful
UX, not a security flaw — the earlier answer conflated "the agent asks for an identifier"
with "the agent trusts an identifier as proof of identity," which are different things. The
actual guardrail is narrower and more useful: identity comes from the authenticated session,
full stop; a customer-supplied order ID is just a convenient lookup/disambiguation key, and
before acting on it the backend must verify it actually belongs to that authenticated
customer (`Order.customer_id` matches the session) — not simply trust whatever ID was typed.
A loyalty/membership ID may additionally be asked for a different reason entirely: it may
be the literal key the external Loyalty Platform indexes by, separate from FulfillIQ's own
customer_id.
**Why it matters:** this is a sharper, more defensible version of "don't trust the claim,
trust the data," now applied to identity instead of just complaint content. It also models
good intellectual honesty for an interview setting — correcting your own prior answer when
new evidence (a real, lived example) contradicts it, rather than defending the first
instinct.

### A12. A capacity estimate is an assumption to verify, not a fact to carry forward
**Concept:** When asked "what's the basis of these RAM estimates — industry standard?" the
honest answer was no: the per-component memory figures in `NFR.md` (FastAPI app, Postgres,
the mock Loyalty service, Docker overhead) are reasonable ballpark numbers based on general
knowledge of how these tools typically behave in small configurations — not a cited
benchmark, and not something actually measured for this project. There's no single
authoritative number for "how much RAM does Postgres use," because it genuinely depends on
configuration and data volume.
**Why it matters:** it's tempting to write a number in a planning document and let it
quietly become treated as fact simply because it's now written down. The stronger practice
is to label an estimate as an estimate at the moment it's made, and name the specific step
that will validate or correct it — here, running `docker stats` against the real containers
once they're deployed in Phase 4, and updating the doc to reflect what's actually measured
rather than what was guessed.
**Where it showed up here:** `docs/02-architecture/NFR.md`'s capacity/resource-footprint
section explicitly flags its own RAM table as an unverified planning estimate, with the
Phase 4 validation step named directly in the document rather than left implicit.

### A13. Packages, pip, and PyPI — where third-party code actually comes from
**Concept:** The dependencies listed in `backend/requirements.txt` (FastAPI, SQLAlchemy,
Alembic, the Anthropic and Stripe SDKs, and so on) are called **packages** or
**libraries** — a different concept from a Cowork "plugin," even though the words sound
alike. The three pieces fit together like this: `requirements.txt` is the project's
shopping list (what's needed, and which exact version); **pip** is the ordering/installer
tool; **PyPI** (the Python Package Index) is the actual online registry/warehouse where
people publish reusable Python code for anyone to use — the same role npm plays for
Node.js, just under a different name. Running `pip install -r requirements.txt` is the one
moment that needs internet access: pip reaches out to PyPI, downloads each package's real
code, and installs it into the local Python environment (a folder called `site-packages`).
After that, the code is sitting on the machine — `import fastapi` works completely offline
from then on, no network needed at runtime.
**Why it matters:** this is the same package-manager-plus-registry pattern behind almost
every modern language (pip/PyPI for Python, npm/the npm registry for JavaScript, and so
on), so recognizing the shape of it once — a manifest file, an installer tool, an online
registry, a local install step that's the only part needing network access — transfers
directly to reading about any other language's dependency system later.
**Where it showed up here:** `backend/requirements.txt`, reviewed and extended with
alembic/httpx/pytest while scaffolding Phase 3 — and the plain `pip install -r
requirements.txt` command that turns that file into actually-installed code on the user's
own machine.

### A14. An exact version pin is a bet that the world won't change under it
**Concept:** This is the second time in this project that `pip install` has broken on an
exact-pinned package (`pydantic==2.10.4` first, now `sqlalchemy==2.0.36`) for the exact same
underlying reason: the pin was written before a brand-new Python version (3.15.2, in this
case) existed, so the pinned release has no code path for handling that Python version's
internals. The first time, it showed up as a failed *compile* (`pydantic-core` trying and
failing to build from source). The second time, it showed up as a runtime `TypeError` deep
inside SQLAlchemy's own type-hint-parsing code — a different-looking failure, but the same
root cause: pin predates the Python version. Confirmed from SQLAlchemy's own changelog that
version 2.0.52 (released after 2.0.36) is the first to say "Python 3.15 is now supported and
tested" — not a guess, a documented fact from the maintainer.
**Why it matters:** an exact pin (`==2.0.36`) is really a snapshot claim — "this exact
combination of package-version and everything-around-it worked, once, at the moment someone
wrote it down." It says nothing about whether it still works on a newer runtime. Being on
the newest Python release (3.15, likely released only weeks before this project started)
makes this friction more likely, not less — brand-new runtimes are exactly where library
maintainers haven't finished catching up yet. The practical pattern that's now shown up
twice: when an install or import fails right after upgrading something fundamental (Python
itself), suspect the pin's age before suspecting the code — check the library's own release
notes for when support for that runtime was actually added, then loosen to a floor (`>=`)
at that version rather than guessing at a number.
**Where it showed up here:** `backend/requirements.txt`'s `sqlalchemy==2.0.36` pin, which
failed with `TypeError: descriptor '__getitem__' requires a 'typing.Union' object but
received a 'tuple'` the moment the real `Mapped[str | None]`-style model classes
(`models/order.py`, `models/claim.py`, `models/remediation.py`) were imported on the user's
actual Python 3.15.2 — changed to `sqlalchemy>=2.0.52`, confirmed fixed by re-running the
same import and seeing all 12 real table names print back correctly.

### B14. A design doc can look complete and still skip "how does this number get computed"
**Concept:** Phase 2's `data-model.md` and `api-contract.md` both looked finished — 13
tables (well, 12 at the time) fully specified, example API responses showing a resolution
with a concrete dollar amount like `"amount": 4.99`. But nothing anywhere actually defined
*how* that number gets calculated. It only surfaced as a real gap once Phase 3 tried to
write the Policy Engine and needed to produce an actual `amount` for an actual claim — at
which point there was genuinely no data in the schema to compute it from (`Order.total_amount`
is the whole order, not any one item's price).
**Why it matters:** an architecture review can pass every box on a checklist (all entities
defined, all endpoints documented, example payloads included) while still hiding a gap
like this, because example payloads make up plausible-looking numbers without anyone
having to justify where they came from. The way this kind of gap actually gets caught isn't
re-reading the doc harder — it's trying to implement the logic for real and hitting the
exact point where you'd have to write `amount = ???` with nothing real to put there. This is
the same shape as the store-credit gap caught earlier in Phase 2, and the capacity-estimate
lesson (A12): documents don't self-verify, implementation does.
**Where it showed up here:** adding the `items` catalog table (Chunk 0 in `data-model.md`,
`backend/app/models/catalog.py`) mid-Phase-3, once building the Policy Engine made the gap
impossible to paper over — rather than inventing a flat per-issue-type amount, which would
have been economically meaningless and hard to defend if asked how the number was chosen.

### A15. Reference/lookup data doesn't always need a hard foreign key
**Concept:** The new `items` table's `sku` column is matched by *value* against
`OrderEvent.item_sku` and `Claim.item_sku` — not a real foreign-key constraint pointing at
`items.sku`. A hard FK would mean the database itself refuses to save an `OrderEvent` whose
`item_sku` doesn't exist in `items` yet; matching by value just means the lookup *works*
when a matching row exists, and returns nothing if it doesn't, with no constraint enforced.
**Why it matters:** `item_sku` on `OrderEvent` and `Claim` was designed in Phase 2 to hold
"whatever SKU string a channel system reports" — free-form, no catalog assumed yet. Forcing
a real FK onto those two columns now, retroactively, would mean every seeded event needs a
pre-existing catalog row before it can exist at all, which is backwards for data that's
meant to represent "whatever the real world sent us," imperfect or not. This is exactly the
same tradeoff `AuditLogEntry.entity_type`/`entity_id` already made in Phase 2 (a deliberate,
named choice there, not an oversight) — some relationships in a schema are better left as
documented-but-unenforced lookups, when forcing referential integrity would fight against
what the data is actually supposed to represent.
**Where it showed up here:** `backend/app/models/catalog.py`'s own docstring documents this
choice directly, rather than leaving it to be rediscovered by reading the migration later.

### B15. An escalated decision should still come with a proposed answer
**Concept:** When the Policy Engine escalates a claim (failed corroboration, or over a
90-day cap), it still computes and saves a full proposed `Resolution` — the remediation
type and dollar amount — just with `status = PENDING_HUMAN_APPROVAL` instead of
`AUTO_APPROVED`. It would have been simpler to escalate with nothing computed yet (no
`Resolution` row at all, just "a human needs to look at this"), but `api-contract.md`'s own
example of `GET /v1/ops/queue` shows every queued item already carrying a proposed
`remediation_type`/`amount` for the agent to approve or reject — not a blank form the agent
fills in from scratch.
**Why it matters:** this is a real product-design choice with a real efficiency
consequence, not just an implementation detail. An agent reviewing an escalation queue can
work far faster clicking "approve" or "reject" on a pre-filled proposal than if every
single escalated item required them to look up the item's price and figure out the right
remediation type by hand. The one case where this isn't possible — the item has no catalog
price at all — is exactly where no proposal can be built, so that one case alone skips
creating a `Resolution` and escalates the complaint directly instead.
**Where it showed up here:** `evaluate_claim()` in `policy_engine.py` always computes
`remediation_type` and `amount` before checking corroboration or the 90-day caps, and only
the two decision branches (not corroborated, over a cap) change `status` to
`PENDING_HUMAN_APPROVAL` rather than skipping the computation entirely.

### A16. "Fail closed" is a pattern to repeat consistently, not a one-off fix
**Concept:** Threat 5 in `threat-model.md` established one specific rule — if the Claim
Interpreter's LLM output is malformed, don't crash and don't guess, escalate to a human
instead. Building the Policy Engine surfaced two more places that same shape of problem can
occur, that weren't anticipated when Threat 5 was written: an `issue_type` the fixed
mapping table doesn't recognize, and an `item_sku` with no catalog entry at all. Both get
handled exactly the same way — log an `AuditLogEntry` explaining what was missing, return
`None` instead of raising an exception, and let the caller (`evaluate_complaint`) route the
complaint to a human.
**Why it matters:** a named principle like "fail closed" isn't a single line of code to
write once — it's a stance to apply every time a new place to fail is discovered, including
ones nobody wrote down in advance. The alternative (a bare `dict[key]` lookup that raises
`KeyError` the one time the input isn't what was expected) is exactly the kind of thing that
looks fine in every test that was thought to write, and then breaks in production on the
first input nobody thought of.
**Where it showed up here:** `policy_engine.py`'s `evaluate_claim()` — both the
`REMEDIATION_TYPE_BY_ISSUE.get(...)` and the catalog `Item` lookup use `.get()`/`None`-checks
and an audit-logged early return, never a bare dictionary index or an unguarded assumption
that a row exists.

### A17. "It's money, so use Decimal" isn't the whole fix -- the column needs a scale too
**Concept:** Every money field in this project (`Order.total_amount`, `Resolution.amount`,
`Item.unit_price`) was already declared as `Mapped[Decimal]` in Python, which felt like
doing the right thing -- `Decimal` instead of `float` is the textbook advice for money. But
the actual audit log still printed `"confirmed for $4.9900000000"` instead of `"$4.99"`.
The real cause: SQLite has no native fixed-point decimal storage type at all. Every numeric
column (declared `NUMERIC`, `NUMERIC(10,2)`, or otherwise) that holds a non-whole number
gets stored as a 64-bit floating-point `REAL` under SQLite's type-affinity rules -- so
`Decimal("4.99")` went in, but a `float` approximation of 4.99 (which isn't exactly
representable in binary floating point) is what actually sat in the database file.
**Why it matters:** picking the "right" Python type is necessary but not sufficient --
the actual storage engine underneath can quietly undo it. The real fix isn't a different
Python type, it's declaring `Numeric(10, 2)` (precision and *scale*) explicitly on the
column. That scale is what tells SQLAlchemy to round a value back to 2 decimal places the
moment it's read out of the database, which is what actually erases the floating-point
noise -- not a storage-format change (SQLite stores it the same way either way), a
read-time correction. This is also exactly the kind of bug that's easy to miss in a demo
with clean round numbers and only shows up once a real pipeline (the Policy Engine reading
real catalog prices, doing real arithmetic) exercises it for real.
**Where it showed up here:** caught by actually reading the real audit log text after a
live run of the Policy Engine + Remediation Executor against real seeded data -- not by
code review, and not by the unit tests either (which only asserted exact Decimal equality
on values that happened to round-trip cleanly in-memory, never through a commit to a real
SQLite file). Fixed in `models/order.py`, `models/claim.py`, and `models/catalog.py` by
declaring `Numeric(10, 2)` explicitly, plus hardening every place a dollar amount gets
written into human-readable text (`policy_engine.py`, `remediation_executor.py`) to format
with `:.2f` regardless, as a second line of defense.

### A18. "Approved" and "executed" are different states -- don't let one component set a timestamp that belongs to the other
**Concept:** The Policy Engine originally set `Resolution.completed_at = utcnow()` the
instant it decided `AUTO_APPROVED`. That's wrong -- approval is a decision, execution is an
action, and they can fail independently (a resolution can be approved and then fail to
execute if Stripe is down, say). Caught and fixed before building the Remediation Executor,
by removing that kwarg from `evaluate_claim()`'s `Resolution(...)` construction so only the
component that actually moves money ever sets the "completed" timestamp.
**Why it matters:** this is the same separation-of-duties principle already named in
`threat-model.md` (Threat 4), but showing up as a subtle field-ownership bug rather than a
big architectural question -- a reminder that "which component should decide this?"
questions don't stop at the big design decisions, they recur at the level of "which
component is allowed to write this specific field."
**Where it showed up here:** `policy_engine.py`'s `evaluate_claim()` no longer sets
`completed_at` under any circumstance; only `remediation_executor.py`'s `_execute_refund`,
`_execute_loyalty_points`, and `_execute_store_credit` set it, and only on confirmed success.

### B16. A refund step in a design doc can hide an undiscovered dependency on another system's state
**Concept:** `threat-model.md` and `api-contract.md` both specified "refund via Stripe," but
nothing in the design traced that a refund has to reference *which original Stripe payment*
it's refunding against -- so when the Remediation Executor was actually built, there was no
`stripe_payment_intent_id` anywhere in the data model to refund against. Fixed by adding
that field to `Order` and generating real test-mode Stripe PaymentIntents at seed time.
**Why it matters:** a design document can name the right external system without tracing the
full data dependency that system requires to actually be called. This is the same shape as
B14 (the item catalog pricing gap) -- the fix is always the same: build the thing for real
and let a missing dependency surface itself, rather than assuming "we said Stripe" means the
integration is actually fully specified.
**Where it showed up here:** `models/order.py` (`stripe_payment_intent_id` column),
migration `5f36dc548555`, and `db/seed.py`'s `_create_test_payment_intent()`, which creates a
real Stripe test-mode PaymentIntent per seeded order so the Remediation Executor has a real
payment to refund against.

### A19. A design contract is a plan, not a status report
**Concept:** The API contract lists about fifteen endpoints, and only some of them exist
in the code. When I pointed to `GET /v1/orders/recent` as a way to find an order ID, I
took it from the contract as if it were running. It had been designed but never built, so
it wasn't in the app or on its `/docs` page. The mistake was mine, not the document's.
**Why it matters:** a design document answers "what should this do," while a running system
answers "what does this do right now." Both are easy to confuse when you're in the middle of
a task, and the person who wrote the design is the most likely to confuse them. The habit
that prevents it is checking the running code (the `/docs` page, the test suite) before
describing something as available, and keeping built and planned endpoints clearly separate.
**Where it showed up here:** live testing of the complaint endpoint. The `/docs` page showed
only the built endpoints, which is how the gap surfaced. The fix was to build the endpoint
with its own tests, rather than work around it.

### A20. Know which machine a shell is on before you write files
**Concept:** This project had two separate computers: a cloud workspace for Claude's work and
Deb's own Windows machine, which holds the real repo. The shell tool that runs on Deb's machine
was used once by mistake for cloud work, and the attempt failed with a permission error. Files
written in one place are invisible in the other, and the publishing tool only accepted files
from the cloud folder it can see.
**Why it matters:** two environments that look the same from the chat can have different
folders, permissions, and tools. Checking where a command runs before writing anything avoids
files ending up in the wrong place or failing silently.
**Where it showed up here:** building the complaint-flow graphic. The fix was to write files
in the cloud workspace, copy them into the folder the publishing tool can read, and publish
from there.

### A21. Rewriting commit history for privacy leaves traces behind
**Concept:** Changing the author email on 66 commits created new commit IDs, so the history on
the branch we publish is different from the one on Deb's machine. The rewrite tool also kept a
backup of the old history under a separate reference, and left lock files behind. Pushing only
the main branch keeps that backup out of the public repo, but the old commits still exist
locally.
**Why it matters:** before making a repo public, check everything that is reachable, not just
the branch you plan to push. A plain `git log --all` shows what else is in the history.
**Where it showed up here:** the commit-email fix before publishing. The push itself only sends
the main branch, so the old-email commits were not published.

### A22. A tool that can read a service may not be allowed to write to it
**Concept:** The cloud workspace could fetch from GitHub but was blocked from pushing, with a
message saying uploads must happen from a terminal on the user's own computer. The same push
succeeded from Deb's machine, which has her credentials.
**Why it matters:** reading and writing often have different permissions. Plan the final
publishing step in the environment that holds the credentials and is allowed to make the change,
and don't assume that a successful read means a write will work.
**Where it showed up here:** the first push to the new GitHub repo.

### A23. Check dependency lists against the code before publishing
**Concept:** The requirements file still listed two packages (passlib and slowapi) that no code
imported. The first was left over from an earlier password approach. The second was added for
rate limiting that was never built. Unused packages add install weight, and they make the
project look less precise than it is.
**Why it matters:** a dependency list is a claim about what the code uses. Before publishing,
search for each import and remove the ones nothing uses.
**Where it showed up here:** removing passlib and slowapi from the requirements file, with a
grep to confirm nothing imported them.

### B17. A metric whose input does not exist yet will read as a real result
**Concept:** The false-approval rate depends on someone flagging a wrong auto-approval, but
nothing could set that flag at first. Shipped alone, the metric would show 0%, which looks like
a good result but means nothing. Two rules came out of it: build the input action in the same
change as the metric, and show "No data yet" instead of 0% when there is nothing to divide by.
**Why it matters:** a dashboard number with an empty input looks like evidence. A reviewer who
sees 0% will assume the system was tested and found clean.
**Where it showed up here:** the Trust and Safety dashboard. The flag action was built together
with the metric, and rates return null when the denominator is zero.

### B18. A chat needs a way to end, and a goodbye needs its own reply
**Concept:** The first version of the chat had no end state. After a refund, saying "bye" still
got the same prompt to describe a problem, and the label above the text box read "What went
wrong?" which looked like the bot asking a question. Fixing it meant three small changes: a
Done control that clears the conversation, a goodbye reply that does not invite another
complaint, and a label that states the purpose instead of asking a question.
**Why it matters:** small wording choices decide whether a conversation feels finished. A
customer who has nothing more to say should be able to leave without being pushed back into the
flow.
**Where it showed up here:** the customer chat page, found through live testing with messages
like "thanks, bye!" and "all good."

### B19. Publish the portfolio before the last feature, and name what is missing
**Concept:** The choice was to publish now and list deployment, a Trust and Safety login, and
retries for failed refunds as the next steps, rather than hold the project until the hosted
version existed. The README states what is built and what is not, so the gaps are visible
rather than hidden.
**Why it matters:** a portfolio that waits for perfection may never be shared. A clear list of
what is not built signals judgment, and it stops a reviewer from thinking a gap was missed by
accident.
**Where it showed up here:** the README's "What's not built yet" section, and the LinkedIn post,
which names the same gaps.

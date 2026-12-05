# Architecture

```mermaid
sequenceDiagram
    participant O as Orchestrator
    participant A as Availability worker
    participant C as Catering worker
    participant P as Pricing worker
    participant H as Approver (human)
    participant R as Reviewer
    O->>O: read_enquiry (parse + injection scan)
    O->>A: delegate(brief: requirements)
    A->>A: search_function_rooms, check_bedrooms
    A-->>O: {"chosen", "bedrooms_ok", "alternatives"}
    O->>C: delegate(brief: venue, dietary, budget)
    C->>C: list_menus, check_dietary
    C-->>O: {"menu_id", "covered", "not_covered"}
    O->>P: delegate(brief: room, dates, headcount, menu, discount asked)
    P->>P: quote_package
    P->>H: apply_discount above 10%?
    H-->>P: approve / decline
    P-->>O: {"quote_id", "total", "escalation"}
    O->>H: place_provisional_hold
    H-->>O: approve / decline
    O->>R: submit_proposal
    R-->>O: approved, or issues (fix once, then escalate)
```

## Key decisions and trade-offs

**Orchestrator-workers rather than one agent with ten tools.** Each worker sees three or fewer tools and a short prompt, which keeps its context small and its job obvious, and the allowlists make whole classes of mistake impossible (a worker cannot hold rooms). The cost is more model calls (17 to 30 spans per enquiry in the trace) and so more latency and tokens. *Rejected:* a single agent (cheaper, but every tool in every context, and no natural place for least privilege) and a fixed workflow with no orchestrator model (cheapest and fully predictable, but brittle on messy enquiries; the offline policy is effectively that workflow, which is why it makes a good test double).

**Structured briefs, never the email.** Workers get JSON requirements, not the customer's text, so an instruction hidden in an email has no path to a tool that acts. This is a stronger defence than the injection pattern scan, which is kept only to flag emails for a person.

**A deterministic reviewer.** The reviewer could be another Claude call, but its job is to check facts against evidence (does this £ figure appear in the quote? was this dietary need checked?), which code does exactly, cheaply and without being persuadable. An LLM reviewer for tone and helpfulness would be a sensible addition on top, not instead.

**Evidence log.** Every successful tool call is recorded with its validated arguments and result. The reviewer only trusts claims it can trace back to that log, so the model cannot cite a quote, hold or menu check that did not happen in this run.

**Human approval as an interface.** `Approver` is a protocol: a console prompt for real use, a recorded policy for demos and evals. Holds are reversible but block inventory; discounts change revenue; both are gated. A 20% ceiling is enforced in the tool itself, below any approver.

**Three model backends.** `ClaudeClient` for live runs (the official SDK, manual tool-use loop, server-side refusal fallback so a classifier decline is retried on a fallback model rather than ending the run), `ScriptedLLM` for exact unit tests, and `OfflinePolicyLLM` so the demo, eval and red team run in CI with no key. The offline policy reads tool results from the conversation exactly as a model would, so the tools, approvals and reviewer are exercised for real.

**Oracle-based evaluation.** Whether a proposal is possible is decided by brute force over the seeded inventory, independent of the agent, so the eval cannot be made to pass by changing what the agent does. Expectations about discounts, holds, dietary needs and injection come from written policy.

## Limitations and next steps

- The email parser is regex-based; in live mode Claude reads the email itself, but the structured `read_enquiry` result is still the only thing passed on. A model-based extractor with validation and retry would handle more phrasing.
- One proposal per enquiry; no negotiation over several emails and no memory of the customer's past bookings.
- The inventory is in memory and resets per run; a real system would hold rooms in a database with expiry.
- The eval has not yet been run live in this repository (no key was available when it was built); costs shown offline are estimates.
- Workers run one after another; availability and catering could run in parallel once the venue is known.

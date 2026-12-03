# Architecture

## Overview

```mermaid
flowchart TB
    subgraph web["web/ (React 19, Vite)"]
        Router[router.jsx<br/>History API, state in the URL]
        Pages[pages: Home, Give, Help, Impact, Volunteer]
        Lib[lib: parcel rules port, shopping list,<br/>donation validation, formatting]
        Client[api.js<br/>fetch, ApiError, useResource]
        Router --> Pages --> Client
        Pages --> Lib
    end
    subgraph api["api/ (FastAPI)"]
        Routes[app.py<br/>roles, validation, error envelope]
        Inv[inventory.py<br/>intake, FEFO, shelf, write-offs]
        Par[parcels.py<br/>vouchers, review rule, pack, cancel]
        Ana[analytics.py]
        Cat[catalogue.py<br/>rules as data]
        Routes --> Inv & Par & Ana
        Inv & Par --> Cat
    end
    Client -- "/api (Vite proxy in dev)" --> Routes
    Inv & Par & Ana --> DB[(MongoDB 8<br/>batches, donations, vouchers,<br/>parcels, writeoffs, counters, meta)]
    Contract[[contract/examples.json]]
    Routes -. "wfb export-contract" .-> Contract
    Contract -. replayed .-> Tests[Vitest + Playwright]
```

### Packing a parcel

```mermaid
sequenceDiagram
    participant V as Volunteer
    participant API
    participant DB as MongoDB
    V->>API: POST /api/parcels {voucher}
    API->>DB: find voucher; count redemptions in 182 days
    alt allowance reached and no coordinator override
        API-->>V: 409 needs_review
    end
    API->>DB: findOneAndUpdate {_id, status: issued} -> redeemed
    loop each template line (then substitutes)
        API->>DB: find usable batches, sort usable_until (index "fefo")
        API->>DB: findOneAndUpdate {_id, quantity >= n} $inc -n
    end
    API->>DB: insert parcel (unique on voucher)
    alt any step fails
        API->>DB: $inc stock back; voucher -> issued
        API-->>V: error
    end
    API-->>V: 201 parcel with pick list
```

## Key decisions and trade-offs

### 1. Conditional single-document writes instead of transactions
*Chosen:* every state change is one `findOneAndUpdate` whose filter encodes the precondition (`status: "issued"`, `quantity >= n`, `status: "packed"`). Steps are ordered so each can be undone: claim the voucher, take stock, insert the parcel; on failure, release stock and reopen the voucher.
*Why:* multi-document transactions need a replica set; the demo, CI and many small deployments run a standalone server. Conditional updates are also cheaper and make the invariants explicit in the query.
*Trade-off:* a crash *between* steps (not an exception) can leave stock taken by an unfinished parcel. The voucher would be redeemed with no parcel, which is visible and repairable (a sweep for redeemed vouchers without parcels). With a replica set the three writes would go in one transaction; the code is structured so that is a local change in `ParcelService.pack`.

### 2. FEFO over a precomputed `usable_until`
Best-before is a quality date, not a safety date, so policy lets tins go out up to 90 days after it, cereal 30 and milk not at all. Storing `usable_until = best_before + grace` at intake turns the policy into a plain range on one field: the partial index `{category, usable_until, _id}` where `quantity > 0` serves "usable stock in this category, earliest first" without filtering, and emptied batches (most of them over time) cost nothing in the index.
*Rejected:* computing the limit at query time (no index can help) and deleting empty batches (loses the audit trail from donation to parcel).

### 3. Two stock views, one packing algorithm
`fill_parcel` takes any `StockView`. `LiveStock` writes to MongoDB; `SnapshotStock` works on an in-memory copy. The preview endpoint uses a snapshot so it never changes stock, and the seed uses a snapshot to simulate twelve weeks (thousands of allocations) in about a second, through exactly the code the API uses. The cost is that a preview can differ from the real pack if someone else packs in between; the pack response is the source of truth and the UI shows it.

### 4. Idempotent intake with a payload hash
The donation document, carrying the `Idempotency-Key` and a SHA-256 of the canonical payload, is written *before* its stock. A unique sparse index makes a concurrent retry fail at that insert; a retry with the same key and payload replays the receipt; the same key with a different payload is a 409. A donation left in state `receiving` (crash between the two writes) is repaired on the next retry by rebuilding its batches. Sparse rather than partial: both behave the same here, and mongomock (used offline) honours sparse but not partial filters.

### 5. Dates as ISO strings, weeks as stored keys
`YYYY-MM-DD` strings sort like dates, index like dates, and behave identically in mongomock, so the offline demo and tests exercise the same queries. Weekly reports group by a `week` (Monday) field written on each document, rather than computing weeks in the pipeline with date operators. This is a deliberate denormalisation: one extra field per document in exchange for simple, portable `$group` stages.

### 6. One recorded contract for both sides
`wfb export-contract` calls the seeded API and saves the responses the site needs. An API test regenerates it and fails if the committed file is stale; Vitest and Playwright replay it with a fake `fetch` / route handler. The web app's port of the parcel rules is tested against templates recorded from the Python implementation. *Rejected:* generating a TypeScript client from OpenAPI (heavier tooling for a JavaScript codebase, and it checks shapes, not values).

### 7. A tiny router and state in the URL
Five pages and a few parameters do not justify a routing library. `router.jsx` (about 50 lines) wraps the History API; lists, filters, tabs, pagination and the selected voucher are query parameters, so every view can be bookmarked or sent to a colleague, and the back button works. Focus moves to the new page's heading on navigation, as a full page load would.

### 8. Design from the subject
The palette comes from a stock room: painted sage shelving, mustard shelf-edge tickets, the deep green of volunteer tabards; status colours are reserved for stock status. Bricolage Grotesque gives headings character; Atkinson Hyperlegible, designed for low-vision readers, sets the body because many visitors read on small, old phones. The shelf is an SVG illustration whose tins encode days of cover, paired with text on a ticket so the meaning never depends on the drawing.

## Testing

| Layer | What | Count |
|---|---|---|
| API unit | catalogue rules, intake, FEFO, idempotency, repair, write-offs, review rule, rollback, Hypothesis conservation property | 47 |
| API integration | FastAPI `TestClient`: auth, roles, validation envelope, pagination, pack/collect flow, contract freshness | 21 |
| Real MongoDB (CI) | validator rejects negative stock, FEFO query uses the `fefo` index, 8 threads never oversell, one winner when packers race for a voucher | 4 |
| Web unit | parcel rules vs recorded templates, list encoding, formatting, form validation, every page and volunteer flow with the replayed contract | 35 |
| Browser | axe on every page and tab in light and dark on desktop and phone, no sideways scroll, shelf, shopping list, packing, review hold, weigh-in | 14 |

## Known limitations

- Tokens are shared secrets per role, not individual accounts; there is no audit of which volunteer packed which parcel.
- The shelf's days of cover use a flat 28-day average; it does not anticipate the pre-Christmas rise visible in the history.
- Stock is counted in items, not weight, so a 1 kg bag of rice and an 85 g noodle pot count the same towards cover.
- Household references come from referrers; the system cannot tell if two references are the same family.

## Next steps

1. Run MongoDB as a replica set and wrap packing in a transaction, keeping the conditional filters as guards.
2. Per-volunteer sign-in with an audit trail, and a coordinator screen for held households.
3. Forecast demand per category (seasonal baseline) so the "we need" list is ahead of shortages.
4. Offline-first volunteer desk (service worker + queued idempotent writes) for the church-hall Wi-Fi.

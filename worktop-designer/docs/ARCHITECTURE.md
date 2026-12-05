# Architecture

```mermaid
sequenceDiagram
    participant U as Customer (browser)
    participant E as engine.js
    participant A as FastAPI
    participant D as MySQL
    U->>E: edits drawing (every keystroke)
    E-->>U: problems or price + board layout (no network)
    U->>A: POST /api/quotes {design, customer}
    A->>A: validate + price again (server is authoritative)
    A->>D: INSERT quote, INSERT revision 1 (one transaction)
    A-->>U: 201 {ref, revision, price}
    U->>A: PUT /api/quotes/AJ-… If-Match: 1
    A->>D: UPDATE quotes SET rev=2 WHERE rev=1 AND status='draft'
    A-->>U: 200, or 409 stale_revision / quote_locked
    U->>A: GET /api/workshop/weeks?hours_tenths=137
    A->>D: window-function report
    U->>A: POST /booking Idempotency-Key: k
    A->>D: lock quote (status draft→booked), UPDATE weeks SET booked=booked+h WHERE booked+h<=capacity, INSERT booking
    A-->>U: 201, or 200 replay, or 409 week_full
```

## Key decisions and trade-offs

**The engine runs in both places.** The price has to update on every keystroke, which rules out a round trip per change, but the workshop must never honour a price the server would not compute. So the engine exists twice: `api/src/worktop_designer/{design,nesting,pricing}.py` and `web/src/lib/engine.js`. The risk is drift; the mitigation is `contract/contract.json`, recorded from the Python code (`ashgrove export-contract`). The Python suite fails if the file is stale, and the JavaScript suite replays all 19 cases and compares the full output, including error messages. *Rejected:* compiling Python to WebAssembly (heavy download for a small engine) and calling `/api/price` on every change (latency, and the site would stop working offline).

**Integer pence and millimetres, round half up.** Both languages compute `floor((2n + d) / 2d)` on integers, so there is no floating-point disagreement about a penny. Bench time is stored in tenths of an hour for the same reason.

**Price follows the boards.** First-fit decreasing onto the longest board, then each board is shrunk to the shortest stock length that still fits. It is not guaranteed-optimal bin packing, but with at most three pieces there is little room for a better layout, it is deterministic (ties broken by piece name, so JavaScript and Python agree), and it is easy to explain to a customer. A larger catalogue would need a proper cutting-stock solver.

**Concurrency by conditional update.** Every write that could race is a single `UPDATE … WHERE <the condition that must still hold>` and the code checks `rowcount`. This avoids `SELECT … FOR UPDATE` round trips and works the same on MySQL and SQLite. The MySQL-only tests start 8 bookings at once into a 50-hour week and check that exactly the number that fit succeed. The `CHECK (booked_tenths <= capacity_tenths)` constraint is a backstop if someone bypasses the service layer.

**Idempotent bookings.** The client generates a key when the customer picks a week and reuses it for retries. A unique constraint on the key turns a duplicate insert into a replay; if two retries race, the loser sees `quote_locked`, finds its own key's booking, and returns that as a `200` replay.

**SQLite for development, MySQL in production.** Tests run in milliseconds on in-memory SQLite and again on a real MySQL 8.4 in CI (`.ci-databases`). In-memory SQLite shares one connection between threads, so it cannot demonstrate isolation; the concurrency tests are therefore MySQL-only rather than pretending.

**Design in the URL.** The design is short enough to live in the query string, which gives sharing, reload and back-button behaviour for free. History is replaced rather than pushed on each edit so the back button leaves the designer instead of undoing keystrokes.

**SVG, not canvas.** Drawings are a few dozen shapes, need text that scales, and must be described to screen readers, so SVG with `role="img"`, `<title>` and a generated `<desc>` is the better fit.

## Limitations and next steps

- Only rectangular pieces and three layouts; no splayed corners, islands with overhangs, or upstands.
- No authentication: the quote reference acts as a bearer secret (unguessable, 31^6 combinations). A real service would email a signed link and add staff roles for the workshop view.
- Payment is out of scope; booking only holds bench time.
- Capacity is one number per week; real scheduling would model two people, machines and drying time.

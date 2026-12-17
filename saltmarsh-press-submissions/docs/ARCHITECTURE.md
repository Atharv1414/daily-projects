# Architecture

```mermaid
sequenceDiagram
    participant A as Author (web)
    participant API as FastAPI
    participant W as windows
    participant S as submissions
    participant P as authors
    A->>API: POST /submissions (Idempotency-Key)
    API->>API: replay if key seen
    API->>W: find_one_and_update {open, genre, room > 0} $inc room −1
    API->>P: insert name, email, token hash (unique per window+email+title)
    API->>S: insert pages, no identity
    API-->>A: ref + token (once)
    participant R as Reader (web)
    R->>API: POST /queue/claim
    API->>S: find_one_and_update {readable, not read by me, lease free} sort priority, received_at
    R->>API: POST /queue/{ref}/read
    API->>S: find_one_and_update {lease is mine and live} $push read
    API->>S: update {reads: $size n} → reading | tiebreak | editor
```

## Collections

| Collection | Holds | Why separate |
|---|---|---|
| `windows` | dates, cap, `received`, `room`, genres | `room` makes "has space" a plain comparison that one update can test and decrement |
| `submissions` | title, pitch, opening, reads, lease, history | everything readers see, and nothing that identifies the author |
| `authors` | name, email, token hash | readers' queries never touch it, so blindness is structural, not a UI promise |
| `readers` | name, role, token hash | |
| `idempotency` | first response per key | TTL index expires keys after 24 h |
| `events` | status changes, who, when | append-only audit trail |
| `meta` | schema version | migrations run on start and are idempotent |

## Decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Capacity | `room` counter, conditional `$inc` | count documents then insert; a transaction | Counting then inserting races. A multi-document transaction needs a replica set and is overkill for one counter. If the later inserts fail, the place is given back (compensation). |
| Duplicate protection | Idempotency-Key replay plus a unique index on (window, email, title key) | only client-side disabling of the button | Double clicks and retries over a bad connection are the normal case. The unique index is the backstop if two requests race past the check. |
| Claiming | `find_one_and_update` with a lease and expiry | assigning manuscripts to readers up front | Volunteers come and go. Leases let abandoned claims return to the queue by themselves, and the atomic update means two readers can't get the same manuscript (tested with threads on a real server). |
| Blindness | the author's identity in its own collection | a `hidden` flag on fields | A projection mistake can't leak what was never in the document. |
| Calibration | additive leniency from shared reads, shrunk by n/(n+8) | z-scoring each reader; an item-response model | Additive leniency is explainable to an editor ("Owen scores 2 points high"). Shrinkage stops a new reader's first few reads from labelling them. A full IRT model would be more accurate but much harder to explain or audit. |
| Combining reads | mean of two; median of three after a tiebreak | always the mean | With a median, one outlier can't carry or sink a book once a third reader has spoken. |
| Calibration freshness | recomputed from all reads on each read and desk view | stored per reader, updated incrementally | About 1,500 reads take milliseconds, and it's always consistent. At 100k reads I would cache per-reader sums and update them with `$inc`. |
| Contract | the API records real responses; both test suites replay them | hand-written mocks | Hand-written mocks drift. Here a changed response fails the API test until the recording is refreshed. |
| Local database | mongomock, with real-server tests marked `mongo` and run in CI | requiring Docker locally | The site and tests run from a clone. Validators, `explain` and concurrency are checked against MongoDB 8 in CI. |
| Front-end routing | a 40-line History API router | React Router | Five routes, and the query-string state is the interesting part. |

## Front end

- Design tokens in `_tokens.scss` with a light and a dark set. Colours were chosen for 4.5:1 contrast and are checked by axe in both themes.
- Two typefaces: Newsreader (headlines, and the manuscript itself, so reading feels like reading a book) and Public Sans (interface).
- Motion: only the count-up on the gauge and a fade on sections below the fold, both off under `prefers-reduced-motion`.
- The tide gauge and calibration chart are SVG drawn from data, with the same numbers available as text.

## Limitations and next steps

- Status tokens are bearer secrets. A real press would email a magic link instead. This demo deliberately never sends email.
- Reader leniency is a single number. Some readers are harsh on prose and generous on premise, so a per-criterion model is the next step.
- The calibration "hit" comparison uses decisions that editors made after seeing raw scores, so it flatters the raw baseline slightly.
- No rate limiting on `/status`. Tokens have 31⁸ possibilities, but a real deployment should throttle by IP.
- Full manuscripts, contracts and author correspondence after a request are out of scope.

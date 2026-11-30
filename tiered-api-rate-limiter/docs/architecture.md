# Architecture and design notes

## Request path

```
HTTP request ──► FastAPI route ──► Depends(charge_<operation>)
                                     │ 1. authenticate: SHA-256(X-API-Key) → client + plan
                                     │ 2. cost = costs[operation]
                                     ▼
                               RateLimiter.check(client, plan, now, cost)
                                     │  one store transaction:
                                     │    for each rule: state → algorithm.evaluate → decision
                                     │    all allowed? write every new state : write nothing
                                     ▼
                               Verdict ──► headers (RateLimit-*, X-RateLimit-*, Retry-After)
                                     │
                         allowed ────┴──── denied → 429 {"error": {"code": "rate_limited", ...}}
```

| Module | Responsibility |
|---|---|
| `algorithms.py` | Five algorithms as pure functions `(state, now, cost) → (Decision, new_state)`. No clock, no I/O. |
| `storage.py` | `MemoryStore` (lock) and `SQLiteStore` (`BEGIN IMMEDIATE`) handing out transactions. |
| `limiter.py` | Applies a plan's rules all-or-nothing and picks the binding rule. |
| `config.py` | Loads and validates `plans.toml`: plans, operation costs, hashed API keys. |
| `api.py` | FastAPI app, auth, rate-limit dependency, headers, error format, Prometheus metrics. |
| `simulation.py` | Seeded traffic generators, algorithm comparison and a thread-contention test. |

## Why the algorithms are pure functions

Rate limiters are hard to test when they read the clock and the database themselves. Here
an algorithm only maps the stored state, the time and the cost to a decision and the next
state. Tests drive them with exact timestamps, the API tests inject a fake clock, and the
same code runs unchanged over any store that can read and write a JSON dict.

## Choosing an algorithm

| Algorithm | State per client | Accuracy | Use it for |
|---|---|---|---|
| Fixed window | 2 numbers | Up to 2× the limit across a boundary | Daily / monthly quotas, where a boundary burst is harmless |
| Sliding window log | 1 timestamp per admitted unit | Exact | Small limits that must never be exceeded |
| Sliding window counter | 3 numbers | Within a few % of exact | Per-minute fairness at any scale |
| Token bucket | 2 numbers | Exact *rate*; allows a full bucket on top | Short-burst control |
| GCRA | 1 timestamp | Identical to token bucket | Burst control with the least state and no refill drift |

Token bucket and GCRA limit the *rate*, not the count in a window: a client that empties the
bucket can spend the refill too, so up to twice the bucket size can arrive in one window.
That is why every plan pairs a short burst rule (bucket) with a minute rule (sliding counter).

## All-or-nothing across rules

A request is checked against every rule inside one store transaction and consumes from all
of them or from none. Without this, a client blocked by the daily cap would still drain its
burst bucket on every retry, and the headers would report allowance that was never usable.

## Concurrency

The check is read → decide → write. Two requests that interleave those steps would both see
"1 remaining" and both get in. `MemoryStore` serialises transactions with a lock.
`SQLiteStore` opens a connection per transaction and starts it with `BEGIN IMMEDIATE`, which
takes SQLite's write lock before the read, so worker processes on one host queue up instead of
racing. `api-rate-limiter contention` fires 400 simultaneous requests from 8 threads at a
limit of 100 and checks exactly 100 are admitted. WAL mode keeps readers off the write lock.

## Headers

- `RateLimit-Policy: "burst";q=10;w=1, "minute";q=60;w=60, ...` lists every rule (IETF
  httpapi rate-limit headers draft).
- `RateLimit: "burst";r=9;t=1` reports the binding rule: the tightest one when allowed, the
  longest wait when denied.
- `X-RateLimit-Limit / -Remaining / -Reset` for existing client libraries.
- `Retry-After` (whole seconds, at least 1) on every 429; the JSON body has the exact value.

## Configuration safety

`plans.toml` is validated at start-up: unknown algorithms, duplicate rule names, keys pointing
at missing plans and operations that cost more than a plan's smallest limit are rejected
before the server accepts traffic. API keys are stored as SHA-256 hashes so the file holds no
secrets. Counters are keyed by `client:plan:rule`, so upgrading a client starts fresh counters.

## Limitations and next steps

- SQLite coordinates processes on one host. Several hosts would need a shared store such as
  Redis, where each algorithm becomes a Lua script; the `Store` interface is the seam for that.
- Expired state is removed by `Store.purge`; a production service would run it on a timer.
- Limits are per API key. Per-IP limits for unauthenticated traffic belong at the edge proxy.

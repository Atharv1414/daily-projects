# 📱 Mobile Usage Rating Engine

A rating and billing engine for **Kittiwake Mobile**, a fictional UK mobile network. It takes the raw call, text and data records that a network produces, works out what each one costs under the customer's plan (inclusive allowance, out-of-bundle rates, 09 premium numbers, EU roaming passes, spend caps) and turns a month of usage into a VAT-inclusive bill. It is written in C# on .NET 10: a pure rating function, a `System.Threading.Channels` ingestion pipeline, SQLite storage and an ASP.NET Core minimal API. Records can arrive twice, out of order or after the bill has gone out, and the bill still comes out right.

## 🏛 Architecture

```mermaid
flowchart LR
    MED[Mediation CSV / JSON] --> API[ASP.NET Core API<br/>API keys + roles]
    API --> PIPE[Channels pipeline<br/>hash subscriber → worker]
    PIPE --> RS[RatingService<br/>dedupe · order check · replay]
    RS --> RATER[Rater<br/>pure function]
    RS --> DB[(SQLite WAL)]
    DB --> BILL[BillingService<br/>immutable bills]
```

Design decisions, trade-offs and limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, `System.Threading.Channels`, SQLite (Microsoft.Data.Sqlite, WAL, SQL migrations), xUnit + `WebApplicationFactory`

## 🧩 The problem

A UK mobile operator gets millions of usage records a day. They are not tidy: the same record is delivered twice, a record from Tuesday turns up after Wednesday's, and some arrive after the month has been billed. Pricing is order-dependent (whoever uses the 251st minute pays for it), and there are rules a simple price-times-quantity cannot handle: 999 is always free, 09 numbers are barred unless the customer opted in, a spend cap must cut usage off at exactly the limit, and EU roaming costs a daily pass. The business question: **can we charge every record exactly once, the same way however it was delivered, without ever changing a bill that has been sent?**

## ✨ Features

- **Pure rating function**: inclusive allowances, per-second charging with a one-minute minimum, a UK numbering-plan classifier (geographic, mobile, 070, 084/087 access + service charges, 09 premium, 080/116/111 free, 999/112, international zones), roaming zones.
- **EU roaming**: a £2.25 daily pass once per UK calendar day, or roam-like-home with a fair-use limit and a per-MB surcharge.
- **Spend caps** (Ofcom bill limits): the record that crosses the cap is charged only the remaining headroom; after that chargeable usage is barred, inclusive usage and emergency calls still work.
- **Idempotent ingestion**: `(source, event_id)` is the key; redelivered records are counted, never rated twice.
- **Order-independent results**: an out-of-order record replays the subscriber's cycle in event-time order, and the replay is audited.
- **Late records**: usage for an already-billed month is rated against that month's allowance and billed next month as "late usage". Issued bills are immutable (a database trigger enforces it).
- **Channels pipeline** with bounded queues and back-pressure; subscribers hashed (stable FNV-1a) to workers so each one's records stay in order.
- **API** with three roles: mediation ingests, the billing team runs bill runs, customer care reads balances, paged usage and bills.
- **Bills**: day-pro-rated rental for mid-month joiners, charges grouped by category, pence rounding once per line, VAT shown as one-sixth.
- **Seeded generator** for messy feeds: heavy-user skew, ~2% duplicate deliveries, ~4% out-of-order, ~0.5% malformed rows, spend caps and mid-month joiners.

## 🚀 Quick start

```bash
dotnet test                                                     # 79 tests
dotnet run --project src/MobileRating.Cli -- demo                # scripted month for two customers
dotnet run -c Release --project src/MobileRating.Cli -- bench 5000 200000 4
dotnet run --project src/MobileRating.Api                        # API on http://localhost:5080
```

The API's local development keys are `mediation-dev-key`, `billing-dev-key` and `care-dev-key` (only their SHA-256 hashes are in `appsettings.json`; replace them for anything real).

```bash
curl -X PUT localhost:5080/v1/subscribers/447700900123 -H 'X-Api-Key: billing-dev-key' \
  -H 'Content-Type: application/json' \
  -d '{"planCode":"KIT-BASIC","joinedOn":"2026-12-01","spendCap":5,"premiumOptIn":false}'
```

## 📟 Example output

`dotnet run -c Release --project src/MobileRating.Cli -- demo` (real output). Amira has a £10 spend cap and no premium opt-in; Tom joined mid-month on a plan with EU roaming included.

```text
Batch 1 (13 records): accepted 13, duplicates 0, late 0, re-rates 0, rejected 0
Redelivered batch 1: accepted 0, duplicates 13, late 0, re-rates 0, rejected 0
Out-of-order record for Tom: accepted 1, duplicates 0, late 0, re-rates 1, rejected 0

Bill run 2026-10: 2 bills, £50.45

  447700900101 · KIT-BASIC · 9 records
    Kittiwake Basic 250                                   1  £   5.00
    UK calls beyond allowance                             1  £  10.00
    Total (VAT £2.50 included)                               £  15.00

  447700900202 · KIT-30GB · 5 records
    Kittiwake SIM-only 30GB (part month from 16 Oct)      1  £   7.23
    Premium-rate calls (09)                               1  £  16.60
    Europe roaming                                        1  £   9.24
    Rest of world roaming                                 1  £   2.38
    Total (VAT £5.91 included)                               £  35.45

Late record for the closed October cycle: accepted 1, duplicates 0, late 1, re-rates 0, rejected 0
  Amira October: 0 min left, charges £10.00 of £10.00 cap, cap reached: True
```

Amira's 70-minute call crosses both her allowance and her £10 cap, so it is charged exactly £10.00 and her later 084, Spanish data and international calls cost nothing; her 999 call is free; her 09 call is barred. Redelivering the whole batch changes nothing.

Against the running API (real responses): a 4.5-hour voice record and an unknown number are rejected with reasons, the barred 09 call is accepted at £0, and customer care cannot ingest.

```text
POST /v1/usage  → {"accepted":1,"duplicates":0,"lateRecords":0,"rerates":0,
                   "rejected":[{"eventId":"e1","errors":["voice duration must be 0-14400 seconds"]},
                               {"eventId":"e3","errors":["unknown subscriber"]}],"replayed":0}
GET  /v1/subscribers/447700900123/balance
                → {"cycle":"2026-12","planCode":"KIT-BASIC","minutesRemaining":250,"textsRemaining":250,
                   "dataMbRemaining":1024,"chargesToDate":0,"spendCap":5,"capReached":false,"recordsRated":1}
POST /v1/usage with care-dev-key → 403
```

### Benchmark (Apple M2, Release build, 203,922 generated records for 5,000 subscribers)

```text
Rater (in memory):     1,429,837 records/s
Pipeline (1 worker):        4,136 rows/s  accepted 199,423, duplicates 3,910, rejected 589, re-rates 156 (64,240 records replayed), batches 409
Pipeline (4 workers):       5,749 rows/s  accepted 199,423, duplicates 3,910, rejected 589, re-rates 45 (22,541 records replayed), batches 612
```

Both worker counts accept, reject and deduplicate exactly the same records (a test checks the rated output is identical too). SQLite's single writer is the limit; the rater itself is not.

## 🏗 Project structure

```text
mobile-usage-rating-engine/
├── MobileRating.slnx, Directory.Build.props, global.json, .editorconfig
├── src/
│   ├── MobileRating.Domain/        Usage + validator, NumberPlan, Roaming, Tariffs, BillingCycle, CycleState, Rater, Billing
│   ├── MobileRating.Application/   RatingService, BillingService, AccountService, Pipeline/ (Channels, CSV),
│   │                               Persistence/ (Database, RatingStore, BatchWriter, Migrations/V00x__*.sql), Seeding/
│   ├── MobileRating.Api/           Program, Endpoints/, Auth/ (API keys + policies), ErrorHandler
│   └── MobileRating.Cli/           demo · bench · generate
├── tests/MobileRating.Tests/       DomainTests, ServiceTests, ApiTests
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Domain modelling of a messy real-world problem**: UK numbering plan, Ofcom pricing rules, roaming, spend caps, UK local-time billing cycles, VAT.
- **Correctness under bad input**: idempotency keys, deterministic replay for out-of-order data, immutable bills with late adjustments, every rejection explained.
- **Concurrency**: bounded `Channel<T>` pipeline with back-pressure, stable partitioning, `BEGIN IMMEDIATE` transactions, busy retries with jittered back-off, a test that two writers never double-spend an allowance.
- **Modern C#**: records, pattern matching, primary constructors, source-generated logging and regexes, `TimeProvider` for testable time, options validation, `IAsyncEnumerable`, `CancellationToken` throughout.
- **API design**: minimal APIs, role-based policies, problem-details errors, pagination, batch limits.
- **Testing and measurement**: 79 xUnit tests (unit, SQLite integration, API via `WebApplicationFactory`, randomised sequences), a reproducible benchmark with real numbers.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

## 📄 License

MIT. See [LICENSE](LICENSE). Kittiwake Mobile is not a real company; all numbers use Ofcom's drama ranges and all data is generated.

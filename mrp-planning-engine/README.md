# 🏭 MRP Planning Engine

A material requirements planning (MRP) engine and API for **Forgeworth Pumps**, a fictional UK maker of centrifugal pumps, submersible pumps and booster sets. Given customer orders, the sales forecast, stock and open orders, it works out what to make and buy, and when, for 96 part numbers across a 26-week horizon. That horizon runs through Christmas, the factory shutdown and the bank holidays. The engine explodes the bill of materials level by level, nets requirements against stock and open orders, and sizes each order with the item's own lot rule. It offsets each order by its lead time in working days and pegs every unit of supply back to the customer order it serves. It also tells the planner which open orders to expedite, push out or cancel, and which weeks will overload the work centres. Planners firm orders through an API that refuses to act on a stale plan.

## 🏛 Architecture

```mermaid
flowchart LR
    subgraph API["Mrp.Api (ASP.NET Core minimal APIs)"]
        E1["/demands, /items/{code}/stock"]
        E2["/runs, /runs/{id}/planned-orders, /messages"]
        E3["/runs/{id}/records, /pegging, /capacity"]
        E4["/runs/{id}/planned-orders/{po}/firm"]
    end
    subgraph APP["Mrp.Application"]
        DS[DemandService<br/>validation]
        PS[PlanningService<br/>run gate + latest plan]
        ST[(MrpStore<br/>SQLite, migrations,<br/>change-log triggers)]
    end
    subgraph DOM["Mrp.Domain (pure, no I/O)"]
        BG[BomGraph<br/>cycles, low-level codes]
        EN[MrpEngine<br/>netting, rescheduling,<br/>lot sizing, pegging]
        LS[LotPolicy<br/>L4L / FOQ / POQ / EOQ]
        WC[WorkingCalendar<br/>bank holidays, shutdown]
        RC[RoughCutCapacity]
    end
    E1 --> DS --> ST
    E2 --> PS
    E3 --> PS
    E4 --> ST
    PS --> ST
    PS --> EN
    EN --> BG
    EN --> LS
    EN --> WC
    PS --> RC
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (Microsoft.Data.Sqlite, embedded SQL migrations, triggers), xUnit + WebApplicationFactory

## 🧩 The problem

A pump is about 25 parts in five levels: castings bought on 25 to 30 day lead times, a motor with its own rotor and stator, bearings and seals shared across every model. A customer order for a booster set in week 6 means bearings must be on order this week. Spreadsheets cannot do that sum across 96 parts, shared components and a Christmas shutdown. Planners end up either short (late orders, overtime) or overstocked (cash tied up in castings). The business questions:

- **What must we order today**, and which orders are already late to release?
- **Which open orders are in the wrong week?** Some should be pulled in, some pushed out, some cancelled.
- **Which customer order is this purchase for?** Buyers need that before they can expedite with confidence.
- **Will the factory cope?** MRP assumes infinite capacity, so which weeks are overloaded?

## ✨ Features

- **BOM graph:** validates the structure (unknown items, zero quantities, self-references). An iterative depth-first search reports the exact cycle, e.g. `MOTOR -> ROTOR -> PUMP -> MOTOR`. Low-level codes put each item at the deepest level it is used. Explosions take scrap allowances and dated engineering changes into account. Where-used queries trace a part up to its end items.
- **Netting in weekly buckets:** works out gross requirements, scheduled receipts, projected available balance, net requirements, planned receipts and planned releases for every item. Safety stock is respected in every week.
- **Forecast consumption:** in each bucket the demand is the greater of customer orders and forecast, so orders consume the forecast rather than adding to it.
- **Rescheduling before reordering:** open orders are pulled in when needed. That only applies within a configurable window, beyond which a new order is planned instead. Orders arriving too early are flagged to push out, with damping so small moves are not suggested. Orders never needed are flagged to cancel.
- **Four lot-sizing rules:** lot-for-lot, fixed order quantity, period order quantity (looks ahead) and Wilson EOQ. Minimum and multiple modifiers can be added, parsed from strings such as `EOQ:85:0.25;mult=5`.
- **Working-day lead times:** the calendar knows England and Wales bank holidays (Easter computed, weekend substitutes for Christmas and Boxing Day) and the Christmas shutdown.
- **Full pegging:** FIFO from stock, then open orders, then planned orders. `Trace` follows a bearing purchase up through motor, pump and booster set to the customer order.
- **Net-change MRP:** SQLite triggers record every demand, stock and supply change. A net-change run replans only the changed items and everything beneath them. A different BOM or set of item parameters forces a full run.
- **Rough-cut capacity:** puts each planned works order's setup and run hours onto its release week at six work centres. Available hours come from the same calendar, so the shutdown week shows zero.
- **API:** API-key auth (keys stored as SHA-256 hashes, compared in constant time) with planner and viewer roles. Errors use RFC 9457 problem details, lists are paged with a server-side cap, and an OpenAPI document is generated.
- **Safe firming:** under `BEGIN IMMEDIATE`, firming refuses a run that is not the latest, a plan whose inputs have changed since, or an order already firmed. Firming several orders from the same plan is allowed.

## 🚀 Quick start

```bash
cd mrp-planning-engine
dotnet run --project src/Mrp.Cli -- demo SEAL-KIT   # plan Forgeworth Pumps and show one item
dotnet run --project src/Mrp.Cli -- bom CP-080      # indented bill
dotnet run --project src/Mrp.Cli -c Release -- bench
dotnet run --project src/Mrp.Api                    # http://localhost:5090, seeds the demo data
```

Demo API keys (only their SHA-256 hashes are in `appsettings.json`): `planner-demo-key` (run MRP, change demand, firm) and `viewer-demo-key` (read only).

## 📟 Example output

`mrp demo SEAL-KIT` (real output). The seal kit is used in every pump and also sold as a spare, with a safety stock of 15:

```text
Forgeworth Pumps MRP, horizon 26 weeks from Mon 7 Dec 2026
  items 96, BOM lines 191, demand lines 418, open orders 50
  deepest low-level code 4

Planned orders: 1179 worth £4,426,205
  works orders 747, purchase orders 432
  of which past due for release 59

Action messages:
  ReleasePastDue         59
  RescheduleIn           25
  RescheduleOut          21
  ReceiptPastDue          4
  DemandBeyondHorizon     1

Time-phased record: SEAL-KIT (low-level code 2, available 25, safety stock 15)
  week of             07 Dec  14 Dec  21 Dec  28 Dec  04 Jan  11 Jan  18 Jan  25 Jan  01 Feb  08 Feb
  gross requirement      125      48     125              84     108     112      91     107     100
  scheduled receipts      26
  projected available      63      15      15      15     123      15     106      15     115      15
  net requirement         89             125              84             112             107
  planned receipt        137             125             192             203             207
  planned release        137     125     192                     203             207             217

Messages for SEAL-KIT:
  ReleasePastDue   PL-SEAL-KIT-00            137  03 Dec -> 07 Dec  Should have been released on 2026-12-03: release now and expedite, or accept a late receipt.
  RescheduleIn     WO-88026                   26  07 Jan -> 07 Dec  Needed 4 week(s) earlier: expedite.

Pegging for PL-SEAL-KIT-00 (137 due 07 Dec, release 03 Dec):
  PL-SEAL-KIT-00 -> PL-CP-100-00 -> SalesOrder SO-7122 (4)
  PL-SEAL-KIT-00 -> PL-CP-100-00 -> SalesOrder SO-7123 (5)
  ...

Rough-cut capacity, first 8 weeks (load / available hours, * = overloaded):
  centre       07 Dec       14 Dec       21 Dec       28 Dec       04 Jan       11 Jan       18 Jan       25 Jan
  ASSY     175/ 170*    103/ 170     172/ 102*      0/   0     107/ 170     180/ 170*    149/ 170     159/ 170
  MACH     218/ 195*    123/ 195     313/ 117*      0/   0      69/ 195     141/ 195      94/ 195     453/ 195*
  WIND     197/ 176*    373/ 176*      0/ 106       0/   0      34/ 176     246/ 176*     25/ 176     248/ 176*
  ...
```

What to read in it. The seal kit uses period order quantity over 2 weeks, so each order covers two buckets, which is why the projected balance alternates. The 2-day lead time means the week of 4 January order is released in the week of 21 December, before the shutdown. The open works order WO-88026 is due 7 January but needed now, so the engine says expedite it rather than ordering more. The capacity check shows what MRP alone hides: machining is 2.3 times over capacity in the week of 25 January, because period-order lumps from several rotors land together.

The API, called with `curl` against a freshly seeded database (real responses, trimmed):

```text
POST /runs {"mode":"Regenerative"}
{"id":1,"mode":"Regenerative","itemsReplanned":96,"plannedOrders":1179,"plannedValue":4426205.15,"messages":110,"elapsedMs":21.547,...}

POST /demands {"id":"SO-8801","item":"SB-065","due":"2027-01-13","quantity":12,"kind":"SalesOrder"}
POST /runs {"mode":"NetChange"}
{"id":2,"mode":"NetChange","itemsReplanned":24,"plannedOrders":1184,"plannedValue":4449784.85,"elapsedMs":3.1084,...}

GET /runs/2/messages?kind=RescheduleOut&limit=2
{"items":[{"kind":"RescheduleOut","item":"CP-050-IMP-CAST","reference":"PO-45001","quantity":25,"currentDate":"2026-12-27",
"suggestedDate":"2027-01-04","text":"Not needed for 2 week(s): push out to free cash and capacity."},...],"offset":0,"limit":2,"nextOffset":2}

POST /runs/1/planned-orders/PL-SB-065-05/firm
{"status":409,"detail":"Run 1 is not the latest plan (run 2 is). Firm from the latest run."}

POST /runs/2/planned-orders/PL-SB-065-05/firm
{"runId":2,"id":"PL-SB-065-05","item":"SB-065","quantity":21,"receiptDate":"2027-01-11","releaseDate":"2027-01-06","status":"Firmed","firmedAs":"WO-F00001"}
```

### ⏱ Benchmark

`mrp bench` (Release build, Apple silicon laptop, best of 5). The product range is scaled by adding pump families. Net change follows one new customer order for one pump:

| families | items | BOM lines | demand lines | regenerative | net change | items replanned | speed-up |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 96 | 191 | 418 | 4.7 ms | 2.0 ms | 24 | 2.3x |
| 40 | 395 | 928 | 1,970 | 26.1 ms | 11.1 ms | 24 | 2.4x |
| 200 | 1,888 | 4,607 | 9,615 | 86.6 ms | 40.5 ms | 24 | 2.1x |
| 800 | 7,488 | 18,407 | 38,661 | 285.4 ms | 155.6 ms | 24 | 1.8x |

A full plan for 7,488 parts takes under a third of a second, so regenerative runs are cheap at this scale. Net change replans 24 items instead of 7,488, but it is only about twice as fast. The rest of the time goes on work that is still proportional to the whole data set: validating the BOM graph, fingerprinting it, grouping demand by item and building the result indexes. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) says what to cache next if this mattered. This is an honest result: the planning arithmetic was never the bottleneck.

## 🏗 Project structure

```text
mrp-planning-engine/
├── Mrp.slnx, Directory.Build.props, global.json, .editorconfig
├── src/
│   ├── Mrp.Domain/          # pure planning logic, no I/O
│   │   ├── Model.cs         # items, BOM lines, demand, receipts, settings, exceptions
│   │   ├── BomGraph.cs      # validation, cycle detection, low-level codes, explosion, where-used
│   │   ├── LotSizing.cs     # L4L, FOQ, POQ, EOQ + min/multiple modifiers, parse/format
│   │   ├── WorkingCalendar.cs # bank holidays (computed Easter), shutdowns, working-day offsets
│   │   ├── MrpEngine.cs     # netting, forecast consumption, rescheduling, pegging, net change
│   │   ├── Results.cs       # time-phased records, planned orders, messages, pegging trace
│   │   ├── Capacity.cs      # rough-cut capacity by work centre and week
│   │   └── DemoData.cs      # seeded Forgeworth Pumps generator (scales for benchmarks)
│   ├── Mrp.Application/     # SQLite persistence, migrations, services
│   │   ├── Persistence/Migrations/V001..V003*.sql
│   │   ├── Persistence/{Database,MrpStore}.cs
│   │   └── Services/{PlanningService,DemandService}.cs
│   ├── Mrp.Api/             # minimal API endpoints, API-key auth, problem details
│   └── Mrp.Cli/             # demo, bom and bench commands
├── tests/Mrp.Tests/         # 61 xUnit tests: domain, engine, store, services, API
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Algorithms in a real domain:** topological ordering (Kahn) for low-level codes, iterative cycle detection with path reporting, FIFO pegging and a recursive trace through the product structure.
- **Correctness by construction and by test:** a worked textbook record checked cell by cell. An invariant test checks that every item, every week, balances (previous + receipts − gross = projected), never breaches safety stock, and pegs every unit. A property test applies random changes with five seeds and shows net change equals a full run exactly.
- **Clean layering:** a pure domain with no I/O and no packages, an application layer with persistence and services, and a thin API. The planning logic is testable in milliseconds without a database.
- **Data integrity under concurrency:** a single-entry gate serialises MRP runs, firming runs under `BEGIN IMMEDIATE` with optimistic staleness checks, and trigger-maintained change logs are what net change depends on.
- **Production API habits:** hashed API keys with role policies, RFC 9457 errors (404/409/422 used correctly), paging with a server cap, options validated at start-up, source-generated logging, and an OpenAPI document.
- **Honest performance work:** real benchmark numbers, with the finding that net change saves less than expected and the reason why.

## 🧪 Running tests

```bash
dotnet restore
dotnet format --verify-no-changes --no-restore
dotnet build --no-restore -c Release -warnaserror
dotnet test --no-build -c Release
```

61 tests, all passing: calendar (Easter, substitutes, shutdown), lot sizing (11 parametrised cases, round trips, bad input), BOM graph, engine (worked record, rescheduling window, push-out damping and cancel, dependent demand with scrap, forecast consumption, horizon, pegging, demo-wide invariants, net change equal to regenerative for 5 seeds, BOM-change fallback, determinism, capacity), store and services (migrations, seed round trip, change log, firming conflicts, validation, concurrent runs) and the API end to end with `WebApplicationFactory`.

## 📄 License

MIT. Forgeworth Pumps and all its data are invented.

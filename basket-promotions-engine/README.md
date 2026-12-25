# 🧺 Basket Promotions Engine

Finds the **cheapest total a shopper can pay** when offers overlap: meal deals, 3 for 2, member prices, "spend £20, save £3" and coupons, all competing for the same items. It proves the answer is the best one, splits every saving across the receipt to the penny, follows UK promotion law by nation and date, and works out fair refunds when only part of an offer comes back.

The shop, **Larkfield Local**, is made up, and so are its prices and baskets.

## 🏛 Architecture

```mermaid
flowchart LR
    T[Till or app] --> API[ASP.NET Core API<br/>quotes, sales, returns]
    M[Pricing team] --> API
    API --> E[Pricing engine]
    E --> B[Group identical units<br/>apply law and eligibility]
    B --> S[Exact solver<br/>dynamic programme + branch and bound]
    S --> A[Penny allocator]
    API --> DB[(SQLite<br/>catalogue versions, receipts, returns)]
```

How the solver works, what was rejected and what is missing: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (embedded migrations, append-only triggers), xUnit + `WebApplicationFactory`

## 🧩 The problem

A basket holds a sandwich, two snacks, three drinks and a pizza. Four offers fit. Which should apply?

The simple way is to work down the list of offers. It is quick, and it overcharges people: using the best-looking offer first can use up an item that another offer needed, or drag the total below "spend £20, save £3". Shoppers notice, and pricing teams cannot explain it.

Trying everything is not an option either, because the number of combinations explodes. This engine gets the exact answer, normally in well under a millisecond.

## ✨ Features

* **Seven kinds of offer:** any N for £X, cheapest free or reduced, buy one get another, meal deals, reduced prices, spend and save, and percentage off the basket. Each can be limited by date, nation, membership, coupon or number of uses.
* **Proven best, or it says so.** If a work limit is reached, the reply carries the largest amount it could be out by.
* **Reasons.** Every offer that was not used says why: one more item needed, members only, beaten by a cheaper mix, restricted by law.
* **"Add this and pay less."** Finds items that complete an offer, and prices each one for real before suggesting it.
* **The law as data.** Multibuys on less healthy food stop on [1 October 2025 in England](https://gov.uk/government/publications/restricting-promotions-of-products-high-in-fat-sugar-or-salt-by-location-and-by-volume-price/restricting-promotions-of-products-high-in-fat-sugar-or-salt-by-location-and-by-volume-price-implementation-guidance), [26 March 2026 in Wales](https://www.gov.wales/restricting-promotion-high-fat-salt-and-sugar-foods-implementation-guidance-part-1-html) and 1 October 2026 in Scotland. Alcohol is never sold under the minimum unit price in Scotland or [Wales](https://www.gov.wales/alcohol-price-rules-change-wales-help-save-lives). This is a simplified model, not legal advice.
* **Fair refunds.** Returning the two paid items of a "3 for 2" does not leave a free one behind. Faulty goods are refunded at the price paid. Any order of returns adds up to exactly what was paid.
* **Safe under retries and races.** A repeated sale is stored once, two tills cannot refund the same item, and two people cannot overwrite each other's catalogue.
* **Impact check.** Replays recent sales against a catalogue *before* it is published, and shows what each offer would give away.

## 🚀 Quick start

You need the .NET 10 SDK.

```bash
dotnet run --project src/Promotions.Cli -c Release -- demo
dotnet run --project src/Promotions.Cli -c Release -- simulate 20000
dotnet run --project src/Promotions.Api --urls http://localhost:5080
```

```bash
curl -s localhost:5080/v1/quotes -H 'X-Api-Key: larkfield-till-demo' -H 'Content-Type: application/json' \
  -d '{"lines":[{"sku":"DRK-SMO","quantity":2},{"sku":"DRK-WAT","quantity":1}],"nation":"england"}'
```

| Route | Role | What it does |
|---|---|---|
| `POST /v1/quotes` | till | Price a basket, with reasons and suggestions |
| `POST /v1/receipts` | till | Record a sale (`Idempotency-Key` header) |
| `GET /v1/receipts/{id}` | till | Read a sale and what has come back |
| `POST /v1/receipts/{id}/returns` | till | Return items and get the refund |
| `GET`, `PUT /v1/catalogue` | pricing | Read or publish (`If-Match` header) |
| `POST /v1/catalogue/impact` | pricing | Try a catalogue on recent sales |

The OpenAPI document is at `/openapi/v1.json`. The two demo keys are in this README on purpose; only their hashes are in the settings file.

## 📟 Example output

The same ten items, priced both ways (`demo`):

```text
OFFERS IN CATALOGUE ORDER
  Lunch deal £4.50                          2 x     -£6.15
  Buy a pizza, get a side half price        1 x     -£0.80
  Total                                             £18.25

BEST COMBINATION
  Buy a pizza, get a side half price        1 x     -£0.80
  Lunch deal £4.50                          1 x     -£3.65
  £3 off when you spend £20                 1 x     -£3.00
  Total                                             £17.75
  Proven cheapest

CHEAPER WITH MORE: sandwich and smoothie cost £6.40
  add Melon and grape pot        and pay £4.50 (-£1.90)

RETURNS: 3 for 2 on drinks, £5.30 paid, both smoothies come back
  ChangedMind  refund £4.35
  Faulty       refund £4.50

TWO WINES IN ENGLAND: £12.00
TWO WINES IN SCOTLAND: £16.75
```

The best answer uses *one* lunch deal where two would fit. The second would drop the spend below £20 and lose the £3.

**20,000 random baskets per row** (`simulate`, one core of an 8-core Mac):

| Items (about) | Catalogue order overcharges | Average when it does | Worst | Median time | 99th percentile | Not proven best |
|---|---|---|---|---|---|---|
| 5 | 3.9% | £0.77 | £2.79 | 32 µs | 0.2 ms | 0 |
| 10 | 17.7% | £0.90 | £2.95 | 46 µs | 0.1 ms | 0 |
| 20 | 39.2% | £0.72 | £4.15 | 91 µs | 0.7 ms | 0 |
| 40 | 70.0% | £0.90 | £5.80 | 338 µs | 98 ms | 253 (1.3%) |

"Catalogue order" is this project's own baseline: each offer in turn, used as often as it fits. The baskets are random and the shop has 14 offers that overlap on purpose, so read the percentages as "it happens a lot when offers overlap", not as a figure for real shops. The last row also shows the cost of being exact: the slowest basket took 0.49 seconds.

## 🏗 Project structure

```text
src/Promotions.Core/   Domain, law, solver, refunds. No I/O.
src/Promotions.Api/    Minimal API, API keys, SQLite stores and migration
src/Promotions.Cli/    Demo and simulation
tests/Promotions.Tests Unit, brute-force, property and API tests
docs/                  Architecture and trade-offs
```

## 🎯 Skills demonstrated

* **Algorithms applied to a business problem:** an exact solver for an NP-hard packing problem, with bounded work and an honest answer when the bound is hit.
* **Testing against an oracle:** 660 random baskets checked to the penny against a separate brute-force engine.
* **API design:** idempotency keys, ETags with `If-Match`, role-based access, problem details, OpenAPI.
* **Data integrity:** append-only versions, triggers, constraints that stop double refunds, exact money arithmetic.
* **Modern C#:** records, pattern matching, polymorphic JSON, `UInt128`, `TimeProvider`, analysers with warnings as errors.

## 🧪 Running tests

```bash
dotnet test -c Release
```

85 tests: exhaustive-search comparison, tiny-limit behaviour, dates and nations, refunds in random order, eight copies of one sale at once, six tills returning the same item at once, and attempts to rewrite history in the database.

## 📄 License

[MIT](LICENSE)

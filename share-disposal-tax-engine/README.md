# 🧮 Share Disposal Tax Engine

When someone in the UK sells shares, how much Capital Gains Tax do they owe? This back-end service reads an investor's trades from several brokers, pairs every sale with the right purchases under UK law, and works out the tax year by year. It also **remembers what it told you**: if a purchase made after 5 April changes a year that had already been reported, it says which sale moved, why, and by how much. It is checked against HMRC's own published examples.

The brokers, funds and investors are made up. This is a portfolio project: a calculator, not tax or investment advice.

## 🏛 Architecture

```mermaid
flowchart LR
    F1[Harbourline CSV] & F2[Northmoor CSV] --> IM[Import<br/>all or nothing, safe to repeat]
    IM --> DB[(SQLite<br/>append-only trades)]
    OPS[Splits, fund income] --> DB
    DB --> SM[SecurityMatcher<br/>same day, 30 days, pool]
    SM --> YC[YearCalculator<br/>losses, exempt amount, rates]
    YC --> API[ASP.NET Core API]
    YC --> FV[(Filed versions)]
    FV --> AM[Amendment report<br/>what changed and why]
    SM --> PL[What-if and allowance planner]
    PL --> API
    AM --> API
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (Microsoft.Data.Sqlite, embedded migrations, append-only triggers), xUnit + `WebApplicationFactory`

## 🧩 The problem

You sell 1,000 shares. You bought them in five lots at five prices, through two brokers. Which ones did you sell? The law does not let you choose:

1. shares bought **the same day** come first;
2. then shares bought in the **next 30 days**, which means a sale made today can depend on something you have not done yet;
3. then everything else, at **average cost**, across every ordinary account you have. ISAs and pensions are left out.

Each broker sees only its own trades, so a broker's report cannot apply these rules properly. A spreadsheet usually applies the third one only. The tax rates also changed in the middle of a tax year, on 30 October 2024.

## ✨ Features

* **The three matching rules**, seen through share splits and consolidations, with rights issues, returns of capital, and the income that accumulation funds keep (which must be added to cost, or it is taxed twice).
* **Exact share counts.** Quantities are fractions, not decimals, so 100 shares after a 1-for-3 consolidation is 33⅓ and selling everything leaves nothing.
* **Not a penny lost.** What was paid always equals the cost used plus the cost left. This is tested on 1,500 random histories.
* **Tax by year:** this year's losses first, then the exempt amount, then older losses only as far as needed. In 2024-25 it finds the split between the old and new rates that costs least.
* **If income is unknown, it gives a range** and not a guess.
* **Provisional figures are marked** until the 30 days have passed.
* **Amendment report:** the figures you filed are kept, and later changes are explained sale by sale.
* **Planning:** try a trade without saving it, or ask how many shares can be sold before the gain passes this year's allowance.
* **Careful imports:** a file loads whole or not at all, with every bad line listed. It handles pence against pounds, UTC times that fall on the next day in London, ISIN check digits, and the same file sent twice.
* **Gaps are found, not hidden.** Selling more than was held names the day and the number missing.
* **Access:** advisers see only their own clients; only the operations team can add a split.

## 🚀 Quick start

```bash
cd share-disposal-tax-engine
dotnet build -c Release

dotnet run -c Release --project src/Cgt.Cli -- story      # one investor, one late purchase
dotnet run -c Release --project src/Cgt.Cli -- compare    # what common shortcuts cost 5,000 investors
dotnet run -c Release --project src/Cgt.Cli -- bench

# The API (the demo keys do not work in Production)
ASPNETCORE_ENVIRONMENT=Development dotnet run -c Release --project src/Cgt.Api --urls http://localhost:5128
```

In a second terminal:

```bash
H='X-Api-Key: demo-marsh'
curl -H "$H" --json '{"id":"jo","name":"Jo Example"}' localhost:5128/investors
curl -H "$H" -X PUT --json '{"taxableIncome":30000}' localhost:5128/investors/jo/years/2024-25/income
curl -H "$H" --data-binary @samples/harbourline.csv localhost:5128/investors/jo/imports/harbourline
curl -H "$H" --data-binary @samples/northmoor.csv localhost:5128/investors/jo/imports/northmoor
curl -H "$H" localhost:5128/investors/jo/years/2024-25
curl -H "$H" "localhost:5128/investors/jo/allowance?security=GB00PENTLA07&date=2025-06-02&price=0.90"
```

## 📟 Example output

`story`: Jo sells at a loss on 2 April, files the year, then buys the shares back at the other broker on 22 April. The loss disappears and the closed year costs £176.56 more.

```text
As at 5 April 2025
  2025-01-22 US00KEELSO01 sold     100 for  18,171.01, gain   5,966.40
      Pool          100 cost  12,204.61
  2025-04-02 GB00PENTLA07 sold   4,000 for   2,874.05, gain    -969.03
      Pool        4,000 cost   3,843.08
  2024-25: net gain 4,997.37, exempt 3,000.00, taxable 1,997.37, tax due 359.52

Amendment to 2024-25: tax £359.52 -> £536.08
  GB00PENTLA07 sold 2025-04-02: gain -969.03 -> 11.84
    was 4,000 from the pool; now 4,000 bought 2025-04-22
```

`compare`: 5,000 simulated investors over four years, 184,919 trades, £5.0m of tax. Each row leaves out one rule and keeps the rest right.

| Shortcut | Years wrong | Typical error | Worst | Overpaid | Underpaid |
|---|---|---|---|---|---|
| Each broker worked out alone | 10.2% | £79 | £2,133 | £121,337 | £125,752 |
| 30-day rule left out | 14.0% | £92 | £9,761 | £590,024 | £211,790 |
| Fund income not added to cost | 15.9% | £145 | £1,431 | £516,684 | £0 |
| All three | 21.9% | £188 | £9,876 | £1,147,769 | £218,625 |

The surprise is the direction: most of these mistakes make people pay **too much**. The sizes depend on the simulated habits and prices. With three other seeds the last row was 14.4%, 26.8% and 27.9% of years, and overpaying was the larger side each time.

`bench` on an 8-core Mac: 288,000 trades a second on one core, 1.1 million on eight. One person with 29,200 trades in a single share takes 98 ms.

## 🏗 Project structure

```text
src/Cgt.Domain        Quantity, SecurityMatcher, YearCalculator, ReliefAllocator, RateTable, SalePlanner (no dependencies)
src/Cgt.Application   broker formats, CSV, ISIN, SQLite store and migrations, filing and amendments
src/Cgt.Api           endpoints, API keys, problem responses
src/Cgt.Cli           story, simulator, comparison, benchmark
tests/Cgt.Tests       HMRC examples, share-by-share model, tax years, imports, API
samples/              two small broker files
```

## 🎯 Skills demonstrated

* Turning legislation into a small, testable domain model, and testing it against the authority's own examples
* Choosing number types on purpose: exact fractions for shares, pennies for money, one rounding rule
* Property-style tests against a second, independent model
* API design: idempotent imports, useful error responses, versioned results, per-user access
* Modern C#: records, pattern matching, nullable types, warnings as errors

## 🧪 Running tests

```bash
dotnet test -c Release
```

69 tests. They include HMRC's examples from the Capital Gains Manual ([CG51560](https://www.gov.uk/hmrc-internal-manuals/capital-gains-manual/cg51560), [CG51590](https://www.gov.uk/hmrc-internal-manuals/capital-gains-manual/cg51590)), helpsheet HS284 and the [GOV.UK rates page](https://www.gov.uk/guidance/capital-gains-tax-rates-and-allowances), 1,500 random histories compared with a model that follows every share, every possible split of the reliefs on a small grid, and eight clients loading the same file at once.

## 📄 License

MIT

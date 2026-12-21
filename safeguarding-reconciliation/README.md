# 🏦 Safeguarding Reconciliation

A back-end service that answers one question every working day for an e-money firm: **is there enough money in the bank to pay every customer back?** It reads the firm's cashbook, its customer ledger and the bank's own statements (ISO 20022 camt.053), pairs them line by line, and works out what the firm owes, what it can count on, and how much to pay in if there is a gap. Where the evidence is weak it **refuses to guess** and gives the item to a person, and it can say how weak the evidence was. A built-in proof stops any result that does not add up from being saved.

The firm is **Pennard Pay**, which is made up, and so is all the data. This is a portfolio project, not a compliance product or legal advice.

## 🏛 Architecture

```mermaid
flowchart LR
    CB[Cashbook CSV] & LG[Customer ledger CSV] & ST["Bank statements<br/>camt.053 XML"] --> IM[ImportService<br/>all or nothing, SHA-256 idempotent]
    IM --> DB[(SQLite<br/>append-only)]
    DB --> RS[ReconciliationService<br/>one version per set of inputs]
    RS --> ME[MatchEngine<br/>8 rules, strongest first]
    ME --> PO[Position<br/>two routes, one answer]
    PO -- "proof holds" --> DB
    ME -- "not sure" --> BR[Breaks work list]
    BR --> MM[Manual match<br/>one proposes, another approves]
    MM --> DB
    API[ASP.NET Core API] --> IM & RS & MM
    CLI["safeguard CLI<br/>simulated firm + answer key"] --> IM & RS & MM
```

Design decisions, trade-offs and limitations are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (Microsoft.Data.Sqlite, embedded migrations, append-only triggers, `CHECK`-enforced proof), ISO 20022 camt.053, xUnit + `WebApplicationFactory`

## 🧩 The problem

When you top up a payment app, the firm must keep your money apart from its own. In the UK the FCA tightened these rules on [7 May 2026](https://www.fca.org.uk/publications/policy-statements/ps25-12-changes-safeguarding-regime-payments-and-e-money-firms), and reconciliation is at the centre of them. The sum sounds easy: add up the balances, look at the bank account, compare. Three things go wrong with that.

* **One customer's debt hides another's shortfall.** If Ann has £100 and Bo is £40 overdrawn, the firm owes £100, not £60.
* **The bank balance includes money that is not really there.** Payments still on their way out, and credits nobody can explain, make it look healthier than it is.
* **Card takings arrive as one lump.** The statement says `CARD SETTLEMENT £1,284.16` and nothing else. Which receipts is that? With 25 receipts there are 33 million combinations, and many of them add up to the right figure *by luck*. A macro that stops at the first one that fits will be wrong, and nobody will notice.

## ✨ Features

* **Eight matching rules, strongest evidence first:** exact reference, bulk-file reference, reference cut short by the bank, all items under one reference (corrections and reversals), amount and date, then three searches for card settlements.
* **It measures luck before it trusts a sum.** For each settlement search the engine estimates how many *wrong* combinations would hit the figure by chance. Several answers, or more than 0.05 expected coincidences, and it refuses with the reason.
* **Order-free matching.** Lines are solved in rounds against the same receipts, and two lines that claim one receipt are both refused, so the order of the file cannot change the result.
* **The proof.** The money that can be counted on is worked out twice, from the firm's books and from the bank's. If the two differ by a penny the run is not saved. The database checks it again with a `CHECK` constraint.
* **Breaks that explain themselves:** in transit, overdue, unknown, booked twice, ambiguous, or different amounts, including a hint when two digits look swapped.
* **Ages in working days,** with bank holidays for England and Wales worked out by rule, so Easter does not turn a normal payment into a late one.
* **Four eyes.** One analyst proposes a manual match and another approves it. A database trigger refuses self-approval, and the two sides must still agree to the penny.
* **Nothing is overwritten.** A late file produces version 2 of a day beside version 1. Asking again with nothing new returns the same run.
* **Careful with files from outside:** no XML entities, statements must add up and follow on from the last one, CSV files are refused whole with every bad line listed.
* **A simulated firm and bank** with nine kinds of fault and a private answer key, so accuracy is measured and not assumed.

## 🚀 Quick start

```bash
cd safeguarding-reconciliation
dotnet build -c Release

# Play 60 working days and mark every automatic match against the answer key
dotnet run -c Release --project src/Safeguarding.Cli -- rehearse

# The same days with a careful engine and with one that takes the first sum that fits
dotnet run -c Release --project src/Safeguarding.Cli -- compare --seeds 10

# The API, fed with simulated files
dotnet run -c Release --project src/Safeguarding.Cli -- files --days 1 --out samples
dotnet run -c Release --project src/Safeguarding.Api --urls http://localhost:5127
curl -H 'X-Api-Key: demo-operator' --data-binary @samples/2026-07-01-cashbook.csv 'localhost:5127/files/cashbook/2026-07-01?name=cashbook'
curl -H 'X-Api-Key: demo-operator' --data-binary @samples/2026-07-01-ledger.csv 'localhost:5127/files/ledger/2026-07-01?name=ledger'
curl -H 'X-Api-Key: demo-operator' --data-binary @samples/2026-07-01-payments.xml localhost:5127/files/statement
curl -H 'X-Api-Key: demo-operator' --data-binary @samples/2026-07-01-cards.xml localhost:5127/files/statement
curl -X POST -H 'X-Api-Key: demo-operator' localhost:5127/runs/2026-07-01
curl -H 'X-Api-Key: demo-priya' localhost:5127/runs/2026-07-01/report
```

The demo keys (`demo-operator`, `demo-priya`, `demo-marcus`) are stored only as SHA-256 hashes. OpenAPI is at `/openapi/v1.json`.

## 📟 Example output

Real output of `rehearse` (last ten of 60 days, seed 7):

```text
day                  owed  can count on      surplus  overdrawn  open
2026-09-10    £783,808.27   £788,382.46    £4,574.19    £198.78    69
2026-09-11    £797,944.00   £803,995.86    £6,051.86     £78.47    49
2026-09-14    £806,104.72   £811,196.20    £5,091.48      £0.00    61
2026-09-15    £821,112.19   £826,012.35    £4,900.16      £0.00    50
2026-09-16    £835,564.17   £840,714.16    £5,149.99      £0.00    51
2026-09-17    £851,963.80   £857,007.12    £5,043.32      £0.00    52
2026-09-18    £862,410.11   £867,020.36    £4,610.25      £0.00    51
2026-09-21    £876,868.16   £881,843.04    £4,974.88    £145.00    63
2026-09-22    £893,932.72   £897,560.19    £3,627.47    £145.00    73
2026-09-23    £901,011.51   £907,464.84    £6,453.33    £145.00    55

60 days, 12,923 bank lines, proof held on every day
days with a shortfall: 1, worst £1,306.17
  of which hidden if overdrawn customers were netted off:       0
  of which hidden by just comparing the bank balance and total: 1

rule                    matches   wrong
Reference                11,783       0
BatchReference               35       0
TruncatedReference          515       0
ReferenceTotal               34       0
AmountAndDate               374       0
CutOffWindow                112       0
CutOffWindowLessOne          22       2
by hand                      21

breaks raised: InTransit 2252, Overdue 74, NotInCashbook 28, AmountDiffers 30, BankDuplicate 14, AmbiguousBatch 16
time per daily run: 21.6 ms
```

The one day with a shortfall is the first, before the firm had paid in any money of its own to cover card receipts in transit. Comparing the bank balance with the total owed would have missed it. In this run netting off overdrawn customers would not have changed any day's verdict; the unit tests show a case where it does.

**Is refusing worth it?** `compare`, 60 days for each of 10 seeds, card settlements only:

| Policy | Matched automatically | Wrong | Wrong % | Left for a person |
|---|---:|---:|---:|---:|
| Refuse weak evidence | 1,318 | 17 | **1.3%** | 223 |
| Take the first sum that fits | 1,465 | 153 | **10.4%** | 60 |

Refusing gives people about one extra match to make every four days, and removes nine in ten of the silent mistakes. It does not remove them all: 1.3% are still wrong. Every other rule made no mistakes in the 60-day run above (12,741 matches).

**Speed** (Apple-silicon Mac): a normal day takes about 22 ms. At 20 times the volume (84,108 bank lines over 20 days) a daily run takes 176 ms. A search over 30 receipts, about a billion combinations, takes 4 ms because it meets in the middle.

## 🏗 Project structure

```
src/Safeguarding.Domain/        pure rules, no I/O
  Position.cs                   what is owed, what can be counted on, the proof
  UkCalendar.cs                 working days and bank holidays
  Matching/                     MatchEngine, BatchSolver, SubsetSum, Breaks
src/Safeguarding.Application/   files, SQLite, services
  Files/                        camt.053 and CSV readers
  Persistence/                  migrations and a small ADO.NET helper
  Services/                     import, reconcile, manual match, report
src/Safeguarding.Api/           minimal API, one key per person, roles
src/Safeguarding.Cli/           simulated firm, rehearsal, comparison, benchmark
tests/Safeguarding.Tests/       78 tests
```

## 🎯 Skills demonstrated

* **Turning a business rule into code that can be checked:** an accounting identity used as a runtime proof and a database constraint
* **Algorithm design with honest limits:** meet-in-the-middle subset sum, plus an estimate of when its answer means nothing
* **Data integrity:** idempotent imports, append-only history, versioned results, write transactions, four-eyes approval
* **Safe parsing** of an international banking format from an untrusted source
* **Measuring correctness** against a known truth, with a baseline, and reporting what is still wrong
* **Testing:** 78 xUnit tests covering randomised invariants, a brute-force oracle, simulated months, database triggers and the HTTP API

## 🧪 Running tests

```bash
dotnet format --verify-no-changes
dotnet test -c Release
```

## 📄 License

MIT, see [LICENSE](LICENSE).
